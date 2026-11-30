"""Storage retention uses only registered versions and respects held storage leases."""

import os
import sqlite3

import pytest

from naiyue_rag.core.errors import StorageError
from naiyue_rag.storage.version_retention import prune_versions
from naiyue_rag.storage.version_types import IndexVersion
from test_index_versions import catalog, version


def make_version(i, **overrides):
    keys = {k: f"{i:064x}" for k in ("bundle_id", "vector_index_id", "bm25_index_id")}
    return IndexVersion.from_dict(version(**(keys | overrides)))


def paths(cat, v):
    return tuple(cat.path.parent / ns / uid for ns, uid in (
        ("artifacts", v.bundle_id), ("vectors", v.vector_index_id), ("bm25", v.bm25_index_id)))


def publish(cat, v, revision):
    for path in paths(cat, v):
        path.mkdir(parents=True, exist_ok=True)
        (path / "data").write_text("index")
    with cat.write() as db:
        cat.publish(db, v, revision)


def registered(cat):
    with sqlite3.connect(cat.path) as db:
        return {v[0] for v in db.execute("SELECT version_id FROM versions")}


def test_prune_respects_reactivation_and_shared_components(tmp_path):
    cat = catalog(tmp_path)
    a, b, c, d = (make_version(i) for i in range(4))
    c = make_version(2, bm25_index_id=b.bm25_index_id)
    for rev, v in enumerate((a, b, c, a, d), 1):
        publish(cat, v, rev)
    stray = cat.path.parent / "artifacts" / ("e"*64)
    stray.mkdir()
    assert prune_versions(cat, 3) == 0
    assert registered(cat) == {v.version_id for v in (a, c, d)}
    assert [p.exists() for p in paths(cat, b)] == [False, False, True]
    assert stray.exists() and all(p.exists() for v in (a, c, d) for p in paths(cat, v))
    assert cat.read().revision == 5


def test_upgrade_keeps_legacy_active_most_recent_on_first_new_publish(tmp_path):
    cat = catalog(tmp_path)
    a, b, c, d = (make_version(i) for i in range(4))
    for rev, v in enumerate((a, b, c), 1):
        publish(cat, v, rev)
    with sqlite3.connect(cat.path) as db:
        # 0.3.2 only moved the active pointer on rollback.
        db.execute("UPDATE active SET version_id=?, revision=4", (a.version_id,))
    publish(cat, d, 5)
    assert prune_versions(cat, 2) == 0
    assert registered(cat) == {a.version_id, d.version_id}


def test_busy_reader_and_writer_defer_with_referenced_components(tmp_path):
    from naiyue_rag.storage.version_lock import storage_lock

    cat = catalog(tmp_path)
    a, b, c = (make_version(i) for i in range(3))
    b = make_version(1, bundle_id=a.bundle_id)
    for rev, v in enumerate((a, b, c), 1):
        publish(cat, v, rev)
    with storage_lock(cat, "build"):
        assert prune_versions(cat, 1) > 0
        assert len(registered(cat)) == 3
    with storage_lock(cat, a.version_id):
        assert prune_versions(cat, 1) == 1
        assert registered(cat) == {a.version_id, c.version_id}
        assert all(p.exists() for p in paths(cat, a))
        assert [p.exists() for p in paths(cat, b)] == [True, False, False]
    assert prune_versions(cat, 1) == 0
    assert registered(cat) == {c.version_id}
    assert not any(p.exists() for p in paths(cat, a))


def test_uncertain_commit_recovers_and_higher_limit_restores_survivors(tmp_path, monkeypatch):
    cat = catalog(tmp_path)
    a, b = make_version(1), make_version(2)
    publish(cat, a, 1)
    publish(cat, b, 2)
    original = cat._commit
    def fail(db):
        raise OSError("injected")
    monkeypatch.setattr(cat, "_commit", fail)
    with pytest.raises(StorageError, match="catalog_commit_uncertain"):
        prune_versions(cat, 1)
    assert registered(cat) == {a.version_id, b.version_id}
    monkeypatch.setattr(cat, "_commit", original)
    assert prune_versions(cat, 2) == 0
    assert all((p / "data").read_text() == "index" for p in paths(cat, a))


def test_symlinks_and_hardlinks_are_never_followed(tmp_path):
    cat = catalog(tmp_path)
    a, b = make_version(1), make_version(2)
    publish(cat, a, 1)
    publish(cat, b, 2)
    external = tmp_path / "keep"
    external.mkdir()
    data = external / "data"
    data.write_text("external")
    source = paths(cat, a)[0]
    (source / "linked").symlink_to(external, target_is_directory=True)
    os.link(data, source / "hardlinked")
    assert prune_versions(cat, 1) == 0
    assert data.read_text() == "external"
    assert not source.exists()


def test_untrusted_top_level_symlink_aborts_prune(tmp_path):
    cat = catalog(tmp_path)
    a, b = make_version(1), make_version(2)
    publish(cat, a, 1)
    publish(cat, b, 2)
    path = paths(cat, a)[0]
    elsewhere = tmp_path / "elsewhere"
    path.rename(elsewhere)
    path.symlink_to(elsewhere, target_is_directory=True)
    with pytest.raises(StorageError, match="catalog_path_invalid"):
        prune_versions(cat, 1)
    assert registered(cat) == {a.version_id, b.version_id}
    assert (elsewhere / "data").read_text() == "index"


def test_crash_after_rename_can_recover_before_or_after_catalog_commit(tmp_path, monkeypatch):
    from naiyue_rag.storage import version_retention

    cat = catalog(tmp_path)
    a, b = make_version(1), make_version(2)
    publish(cat, a, 1)
    publish(cat, b, 2)
    commit = cat._commit

    class SimulatedExit(BaseException):
        pass

    monkeypatch.setattr(cat, "_commit", lambda db: (_ for _ in ()).throw(SimulatedExit()))
    with pytest.raises(SimulatedExit):
        prune_versions(cat, 1)
    assert registered(cat) == {a.version_id, b.version_id}
    assert not any(p.exists() for p in paths(cat, a))
    monkeypatch.setattr(cat, "_commit", commit)
    assert prune_versions(cat, 2) == 0
    assert all((p / "data").exists() for p in paths(cat, a))

    def partially_removed(path):
        (path / "data").unlink()
        raise OSError("disk failure")

    with monkeypatch.context() as patch:
        patch.setattr(version_retention.shutil, "rmtree", partially_removed)
        with pytest.raises(StorageError, match="catalog_cleanup_failed"):
            prune_versions(cat, 1)
    assert registered(cat) == {b.version_id}
    # Reactivating identical content creates canonical directories independent of
    # the retired copies. The half-unlinked copy must never be restored.
    publish(cat, a, 3)
    assert prune_versions(cat, 2) == 0
    assert all((p / "data").read_text() == "index" for p in paths(cat, a))
    assert not list((cat.path.parent / ".retired-index-components").iterdir())


def test_linked_catalog_is_never_pruned(tmp_path):
    cat = catalog(tmp_path)
    a, b = make_version(1), make_version(2)
    publish(cat, a, 1)
    publish(cat, b, 2)
    alias = tmp_path / "backup.sqlite3"
    os.link(cat.path, alias)
    with pytest.raises(StorageError, match="catalog_path_invalid"):
        prune_versions(cat, 1)
    assert registered(cat) == {a.version_id, b.version_id}


def test_old_versions_do_not_accumulate_open_database_handles(tmp_path, monkeypatch):
    from contextlib import contextmanager
    from naiyue_rag.storage import version_retention

    cat = catalog(tmp_path)
    for rev in range(1, 7):
        publish(cat, make_version(rev), rev)
    lock = version_retention.storage_lock
    live = []

    @contextmanager
    def measured(catalog, key, **options):
        with lock(catalog, key, **options):
            if key in ("build", "prune"):
                yield
                return
            live.append(key)
            try:
                assert len(live) == 1
                yield
            finally:
                live.remove(key)

    monkeypatch.setattr(version_retention, "storage_lock", measured)
    assert prune_versions(cat, 1) == 0
    assert registered(cat) == {make_version(6).version_id}


def _hold_in_other_process(settings, version_id, pipe):
    from naiyue_rag.storage.index_catalog import IndexCatalog
    from naiyue_rag.storage.version_lock import storage_lock

    with pipe, storage_lock(IndexCatalog(settings), version_id):
        pipe.send("held")
        if not pipe.poll(60):
            raise RuntimeError("parent never released test reader")
        pipe.recv()


def test_reader_in_another_process_defers_just_its_version(tmp_path):
    from multiprocessing import get_context

    cat = catalog(tmp_path)
    versions = [make_version(i) for i in range(3)]
    for rev, v in enumerate(versions, 1):
        publish(cat, v, rev)
    old, retired, active = versions
    context = get_context("spawn")
    parent, child = context.Pipe()
    reader = context.Process(target=_hold_in_other_process, args=(cat.settings, old.version_id, child))
    reader.start()
    child.close()
    try:
        assert parent.poll(30) and parent.recv() == "held"
        assert prune_versions(cat, 1) == 1
        assert registered(cat) == {old.version_id, active.version_id}
        assert all(p.is_dir() for p in paths(cat, old))
        assert all(not p.exists() for p in paths(cat, retired))
    finally:
        parent.send("release")
        parent.close()
        reader.join(30)
        if reader.is_alive():
            reader.terminate()
            reader.join(30)
    assert reader.exitcode == 0
    assert prune_versions(cat, 1) == 0
    assert registered(cat) == {active.version_id}


def test_readonly_legacy_snapshot_uses_catalog_pin_until_gc_can_detach(tmp_path, monkeypatch):
    import errno
    from pathlib import Path
    import shutil

    from naiyue_rag.storage.version_lock import reader_lock

    cat = catalog(tmp_path)
    old, active = make_version(1), make_version(2)
    publish(cat, old, 1)
    publish(cat, active, 2)
    directory = cat.path.parent / "version-locks"
    shutil.rmtree(directory)  # Emulate a 0.3.2 snapshot.
    mkdir = Path.mkdir

    def readonly(path, *args, **kwargs):
        if path == directory:
            raise PermissionError(errno.EROFS, "read-only test mount")
        return mkdir(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "mkdir", readonly)
        with reader_lock(cat, old.version_id):
            assert not directory.exists()
            patch.undo()  # A separate writer has a writable view of the same store.
            assert prune_versions(cat, 1) > 0
            assert registered(cat) == {old.version_id, active.version_id}
            assert all(p.exists() for p in paths(cat, old))
    assert prune_versions(cat, 1) == 0
    assert registered(cat) == {active.version_id}


def test_readonly_legacy_reader_prefers_existing_build_guard_and_rejects_unsafe_version_guard(
    tmp_path, monkeypatch
):
    import errno

    from naiyue_rag.storage.version_lock import VersionBusy, reader_lock, storage_lock

    cat = catalog(tmp_path)
    old, active = make_version(1), make_version(2)
    publish(cat, old, 1)
    publish(cat, active, 2)
    guard = cat.path.parent / "version-locks" / old.version_id
    guard.unlink()
    create = os.open

    def readonly(path, flags, *args, **kwargs):
        if path == guard and flags & os.O_CREAT:
            raise PermissionError(errno.EACCES, "read-only directory")
        return create(path, flags, *args, **kwargs)

    monkeypatch.setattr(os, "open", readonly)
    with reader_lock(cat, old.version_id):
        assert not guard.exists()
        with pytest.raises(VersionBusy), storage_lock(cat, "build", exclusive=True, blocking=False):
            pytest.fail("missed existing build guard")
        # This pin is independent of ordinary catalog commits.
        with cat.write() as db:
            db.execute("UPDATE active SET revision=revision+1")
    guard.symlink_to(tmp_path / "missing")
    with pytest.raises(StorageError, match="catalog_path_invalid"), reader_lock(cat, old.version_id):
        pytest.fail("an unsafe guard must not result in an unguarded read")


def test_first_collector_creating_build_guard_during_legacy_pin_switches_reader(tmp_path, monkeypatch):
    from contextlib import contextmanager
    import errno
    from pathlib import Path
    import shutil
    from naiyue_rag.storage import version_lock

    cat = catalog(tmp_path)
    obj = make_version(1)
    publish(cat, obj, 1)
    directory = cat.path.parent / "version-locks"
    shutil.rmtree(directory)
    mkdir = Path.mkdir
    original = version_lock._sqlite_lock

    def readonly(path, *args, **kwargs):
        if path == directory and not path.exists():
            raise PermissionError(errno.EROFS, "read-only test mount")
        return mkdir(path, *args, **kwargs)

    @contextmanager
    def racing_guard_creation(path, **options):
        with original(path, **options):
            if path == cat.path and not options.get("exclusive") and not directory.exists():
                # A writable collector provisions and drains after the reader's
                # first guard lookup but before it can use the snapshot.
                mkdir(directory)
                (directory / "build").touch()
            yield

    monkeypatch.setattr(Path, "mkdir", readonly)
    monkeypatch.setattr(version_lock, "_sqlite_lock", racing_guard_creation)
    with version_lock.reader_lock(cat, obj.version_id):
        with pytest.raises(version_lock.VersionBusy), version_lock.storage_lock(
            cat, "build", exclusive=True, blocking=False
        ):
            pytest.fail("reader missed collector publication")
        with cat.write() as db:
            db.execute("UPDATE active SET revision=revision+1")


def test_same_process_reader_waits_for_create_fd_close_before_using_sqlite(tmp_path, monkeypatch):
    """Force a second thread to open the just-created inode during provisioning."""
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import contextmanager
    import threading
    from naiyue_rag.storage import version_lock

    cat = catalog(tmp_path)
    created, observed = threading.Event(), threading.Event()
    local = threading.local()
    operations = []
    creation_lock = threading.Lock()
    close_fd = os.close
    sqlite_lock = version_lock._sqlite_lock

    class ObserveContention:
        def __enter__(self):
            if getattr(local, "reader", False) and created.is_set():
                observed.set()
            creation_lock.acquire()

        def __exit__(self, *args):
            creation_lock.release()

    def suspend_close(fd):
        if getattr(local, "creator", False):
            created.set()
            assert observed.wait(10)
            close_fd(fd)
            operations.append("closed")
        else:
            close_fd(fd)

    @contextmanager
    def observe_sqlite(path, **options):
        if getattr(local, "reader", False):
            operations.append("sqlite")
            observed.set()
        with sqlite_lock(path, **options):
            yield

    def read():
        local.reader = True
        assert created.wait(10)
        with version_lock.storage_lock(cat, "build"):
            pass

    def create():
        local.creator = True
        with version_lock.storage_lock(cat, "build"):
            pass

    monkeypatch.setattr(version_lock, "_PROVISION", ObserveContention(), raising=False)
    monkeypatch.setattr(os, "close", suspend_close)
    monkeypatch.setattr(version_lock, "_sqlite_lock", observe_sqlite)
    with ThreadPoolExecutor(max_workers=2) as pool:
        reader = pool.submit(read)
        pool.submit(create).result(10)
        reader.result(10)
    assert operations == ["closed", "sqlite"]


def test_build_guard_allows_ordinary_transient_rollback_journal(tmp_path):
    from naiyue_rag.storage.version_lock import reader_lock, storage_lock

    cat = catalog(tmp_path)
    publish(cat, make_version(1), 1)
    journal = cat.path.parent / "version-locks" / "build-journal"
    journal.touch()
    with reader_lock(cat, "build"):
        assert cat.read().revision == 1
    journal.unlink()
    journal.symlink_to(tmp_path / "elsewhere")
    with pytest.raises(StorageError, match="catalog_path_invalid"), storage_lock(cat, "build"):
        pytest.fail("a redirected journal was accepted")
