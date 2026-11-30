"""Retire registered index versions and their unshared component directories."""

from collections import Counter
import logging
import os
import re
import shutil
from uuid import uuid4

from ..core.errors import StorageError
from .version_lock import VersionBusy, drain_legacy_readers, storage_lock


LOGGER = logging.getLogger(__name__)
# Items in this private directory are either awaiting the SQLite commit or ready
# to unlink. Only the former can be restored after an interrupted transaction.
_ITEM = re.compile(r"(staged|discard)-(artifacts|vectors|bm25)-([a-f0-9]{64})-([a-f0-9]{32})")


def _components(version):
    return (("artifacts", version.bundle_id), ("vectors", version.vector_index_id),
            ("bm25", version.bm25_index_id))


def _source(catalog, key):
    namespace, uid = key
    path = catalog.bundles._path(uid, namespace=namespace, error_code="catalog_path_invalid")
    if path.resolve() != path:
        raise StorageError("catalog_path_invalid")
    return path


def _trash(catalog):
    path = catalog.path.parent / ".retired-index-components"
    if path.resolve() != path or path.exists() and not path.is_dir():
        raise StorageError("catalog_path_invalid")
    return path


def _items(trash):
    if not trash.exists():
        return
    for path in trash.iterdir():
        match = _ITEM.fullmatch(path.name)
        if match is None or path.resolve() != path or not path.is_dir():
            raise StorageError("catalog_path_invalid")
        state, ns, uid, _ = match.groups()
        yield state, (ns, uid), path


def _registered(catalog, db):
    active = catalog.current(db)
    rows = db.execute("""
        SELECT version_id, length(CAST(descriptor_json AS BLOB)),
               CASE WHEN length(CAST(descriptor_json AS BLOB)) <= ? THEN descriptor_json END
        FROM versions ORDER BY version_id=? DESC, rowid DESC
    """, (catalog.settings.max_manifest_bytes, active.version.version_id if active else None))
    versions = [catalog._decode(uid, raw, size) for uid, size, raw in rows]
    if active is None and versions:
        raise StorageError("catalog_integrity_failed")
    return versions


def _recover_staged(catalog, trash, references, changed):
    # Only fully staged items whose descriptors survived a previous transaction
    # can be restored. A fresh build of the same content always takes precedence.
    discard = []
    for state, key, path in list(_items(trash)):
        if state == "staged" and key in references:
            original = _source(catalog, key)
            if not original.exists():
                os.rename(path, original)
                changed.update((trash, original.parent))
                continue
        discard.append(path)
    return discard


def _detach(catalog, keep_versions, trash):
    deferred = 0
    changed = set()
    with catalog.write() as db:
        versions = _registered(catalog, db)
        references = Counter(key for version in versions for key in _components(version))
        discard = _recover_staged(catalog, trash, references, changed)
        for version in versions[keep_versions:]:
            # Readers recheck the active pointer after obtaining their lease.
            # While the catalog is write-locked this inactive version cannot
            # acquire a new legitimate reader. Only one guard FD is needed.
            try:
                with storage_lock(catalog, version.version_id, exclusive=True, blocking=False):
                    for key in _components(version):
                        references[key] -= 1
                        if references[key]:
                            continue
                        original = _source(catalog, key)
                        if not original.exists():
                            continue
                        if not trash.exists():
                            trash.mkdir(mode=0o700)
                            changed.add(trash.parent)
                        ns, uid = key
                        target = trash / f"staged-{ns}-{uid}-{uuid4().hex}"
                        os.rename(original, target)
                        changed.update((trash, original.parent))
                        discard.append(target)
                    db.execute("DELETE FROM versions WHERE version_id=?", (version.version_id,))
            except VersionBusy:
                deferred += 1
        for parent in changed:
            catalog.bundles._sync_directory(parent)
    # Only committed material may be partially unlinked. Distinct names
    # prevent restoring a half-deleted directory after a crash during rmtree.
    ready = []
    for path in discard:
        if path.name.startswith("staged-"):
            committed = path.with_name(path.name.replace("staged-", "discard-", 1))
            os.rename(path, committed)
            path = committed
        ready.append(path)
    if ready:
        catalog.bundles._sync_directory(trash)
    return ready, deferred


def _restore_after_failure(catalog, trash):
    # COMMIT can report failure before or after persisting. Consult the actual
    # descriptors and restore still-referenced, fully staged items only.
    try:
        with catalog.write() as db:
            references = {key for v in _registered(catalog, db) for key in _components(v)}
            changed = set()
            _recover_staged(catalog, trash, references, changed)
            for parent in changed:
                catalog.bundles._sync_directory(parent)
    except Exception as exc:
        LOGGER.error("index_retention_recovery_deferred error_type=%s", type(exc).__name__)


def prune_versions(catalog, keep_versions):
    """Reclaim stale versions; a nonzero return requests a retry after contention."""
    if type(keep_versions) is not int or keep_versions < 1:
        raise StorageError("catalog_invalid_request")
    if not catalog.path.exists():
        return 0
    try:
        with storage_lock(catalog, "prune", exclusive=True, blocking=False):
            with storage_lock(catalog, "build", exclusive=True, blocking=False):
                # A hard-linked SQLite catalog would mutate another copy too.
                database = catalog.path
                for suffix in ("", "-journal", "-wal", "-shm"):
                    sidecar = database.with_name(database.name + suffix)
                    try:
                        links = sidecar.lstat().st_nlink
                    except FileNotFoundError:
                        continue
                    if links != 1:
                        raise StorageError("catalog_path_invalid")
                drain_legacy_readers(catalog)
                trash = _trash(catalog)
                try:
                    ready, deferred = _detach(catalog, keep_versions, trash)
                except Exception:
                    _restore_after_failure(catalog, trash)
                    raise
            # Readers and builders of live or newly published versions can now
            # run while this potentially large recursive unlink is in progress.
            for retired in ready:
                shutil.rmtree(retired)
            return deferred
    except VersionBusy:
        return 1
    except OSError:
        raise StorageError("catalog_cleanup_failed") from None
