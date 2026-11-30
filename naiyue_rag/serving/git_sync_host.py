"""Run a pinned Git snapshot through the existing RAG writer."""
from contextlib import asynccontextmanager
import asyncio
import hashlib

from ..core.chunking_policy import chunking_profile
from ..core.encoding_settings import digest
from ..encoding.sparse_tokenizer import tokenizer_fingerprint
from ..ingestion.file_integrity import BM25_VERSION, CHROMA_VERSION, POLICY_ID
from ..ingestion.git_source import GitSource
from ..storage.git_sync_store import SyncError
from .git_sync import GitSync, active_identity


class GitIngestion:
    def __init__(self, settings, manager, registry, ingest):
        self.manager = manager
        self.ingest = ingest
        self.git = GitSource(settings.git_sync, settings.git_sync.git_timeout_seconds, settings.storage)
        source_fields = {name: getattr(settings.git_sync, name)
                         for name in ("repository_path", "remote", "branch", "source_directory")}
        self.source = digest(source_fields)
        encoding = registry.encoding_settings()
        self.build = digest({
            "ingestion": settings.ingestion.to_dict(),
            "chunking": chunking_profile(settings.ingestion),
            "retrieval_view": POLICY_ID,
            "model": encoding.model_space_id,
            "representation": encoding.representation_id,
            "tokenizer": tokenizer_fingerprint(settings.sparse),
            "chroma": [settings.chroma.collection_name, CHROMA_VERSION],
            "bm25": [settings.bm25.to_dict(), BM25_VERSION],
            "storage_limits": {
                name: getattr(settings.storage, name)
                for name in ("max_file_bytes", "max_documents", "max_chunks", "max_bundle_bytes",
                             "max_manifest_bytes")
            },
        })

    def __call__(self, job):
        baseline = job.baseline()
        remote_url = self.git.remote_url(job)
        source_identity = digest([self.source, hashlib.sha256(remote_url).hexdigest()])
        if baseline is not None and baseline["source"] != source_identity:
            raise SyncError("sync_source_conflict")
        with self.git.snapshot(job, remote_url) as sha:
            return self._apply(job, sha, baseline, source_identity)

    def _apply(self, job, sha, baseline, source_identity):
        active = self.manager.catalog.read()
        base = active_identity(active)
        same_base = baseline is not None and base is not None and baseline["active"] == base
        compatible = same_base and baseline["build"] == self.build
        previous = baseline["manifest"] if baseline else {}

        def publish(candidate, counts):
            def record(target, changed):
                if job.stop.is_set():
                    raise SyncError("sync_interrupted")
                identity = active_identity(target)
                result = {"outcome": "published" if changed else "unchanged",
                          "revision": target.revision, "bundle_id": target.version.bundle_id, **counts}
                job.publishing(base, identity, result, {
                    "source": source_identity, "build": self.build, "commit": sha,
                    "manifest": manifest, "active": identity,
                    "source_directory": self.git.settings.source_directory,
                })
                return result

            if candidate is None:
                result = record(active, False)
                if active_identity(self.manager.catalog.read()) != base:
                    raise SyncError("sync_revision_conflict")
                return result

            result = None

            def record_intent(receipt):
                nonlocal result
                result = record(receipt.active, receipt.status == "activated")

            self.manager._activate(candidate, expected_revision=active.revision if active else 0,
                                   before_publish=record_intent)
            return result

        if compatible and baseline["commit"] == sha:
            manifest = previous
        else:
            manifest = self.git.manifest(job, sha, tracked=baseline is not None)
        if compatible and manifest == previous:
            return publish(None, dict(added=0, updated=0, removed=0, encoded=0))
        def observe(**updates):
            if job.stop.is_set():
                raise SyncError("sync_interrupted")
            job.update(**updates)

        return self.ingest(
            expected_revision=active.revision if active else 0,
            manifest=manifest, previous_manifest=previous, reuse_source=same_base,
            blob=lambda oid: self.git.blob(job, oid), observe=observe, publish=publish,
        )


@asynccontextmanager
async def open_git_sync(settings, manager, registry, ingest, *, after_sync=None):
    if settings.git_sync is None:
        yield None
        return
    def open_service():
        run = GitIngestion(settings, manager, registry, ingest)
        days = settings.git_sync.interval_days
        keep = settings.git_sync.keep_versions
        sync = GitSync(manager.catalog.path.parent, run, manager.catalog.read, interval_days=days,
                       identity=digest([run.source, run.build, days, keep]),
                       shutdown_timeout_seconds=settings.service.shutdown_timeout_seconds)
        sync.__enter__()
        try:
            from ..storage.version_retention import prune_versions
            sync.start_maintenance(after_sync, lambda: prune_versions(manager.catalog, keep), keep_versions=keep)
            sync.start_timer()
        except BaseException:
            sync.close()
            raise
        return sync

    startup = asyncio.create_task(asyncio.to_thread(open_service))

    async def close_service():
        sync = await startup
        await asyncio.to_thread(sync.close)

    try:
        yield await asyncio.shield(startup)
    finally:
        # Cancellation of the lifespan cannot cancel work already running in the thread.
        if not startup.done() or (not startup.cancelled() and startup.exception() is None):
            closing = asyncio.create_task(close_service())
            cancellation = None
            while not closing.done():
                try:
                    await asyncio.shield(closing)
                except asyncio.CancelledError as exc:
                    cancellation = exc
            closing.result()
            if cancellation is not None:
                raise cancellation
