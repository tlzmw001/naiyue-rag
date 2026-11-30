"""Failures keep ownership; business mutations are not native maintenance."""
from pathlib import Path
import threading
import pytest
from test_application_runtime import runtime_job, native_query, safe_ambient, offline


def test_business_stamp_excludes_windows_native_paths(monkeypatch):
    from pathlib import PureWindowsPath
    import naiyue_rag.storage.query_cache as module
    root = PureWindowsPath('C:/kb/vectors/version')
    stamp = ((str(root / 'chroma' / 'chroma.sqlite3'), 1),
             (str(root / 'ready.json'), 2), (str(root / 'chroma-other'), 3))
    monkeypatch.setattr(module, 'Path', PureWindowsPath)
    assert module.business_stamp(stamp, root) == stamp[1:]


def test_failed_native_close_retains_ownership_for_retry():
    from naiyue_rag.storage.query_cache import QueryResourceCache
    from naiyue_rag.core.errors import StorageError
    class Client:
        calls = 0
        def close(self):
            self.calls += 1
            if self.calls == 1:raise OSError('synthetic')
    cache = QueryResourceCache();client = Client();cache.clients['test'] = client
    with pytest.raises(StorageError, match='chroma_close_failed'):cache.clear()
    assert cache.clients == {'test': client}
    cache.clear()
    assert not cache.clients and client.calls == 2


@pytest.mark.parametrize('shared', [False, True])
def test_cold_business_mutation_is_rejected(runtime_job, monkeypatch, shared):
    runtime, _, _ = runtime_job
    runtime.ingest(expected_revision=0)
    from naiyue_rag.storage.query_cache import QueryResourceCache
    from naiyue_rag.serving.resources import VersionResources
    from naiyue_rag.core.errors import StorageError
    from naiyue_rag.serving import RetrievalError
    resources = VersionResources() if shared else QueryResourceCache()
    original = runtime.manager._audit
    active = runtime.manager.catalog.read()
    path = runtime.manager.bundles._path(active.version.bundle_id) / 'documents.json'
    def changed(*args):
        value = original(*args)
        path.write_bytes(path.read_bytes() + b' ')
        return value
    monkeypatch.setattr(runtime.manager, '_audit', changed)
    context = resources.lease(runtime.manager) if shared else resources.use(runtime.manager)
    try:
        with pytest.raises((StorageError, RetrievalError)):
            with context:
                if not shared:runtime.manager._audit(active.version.bundle_id, runtime.manager.chroma_settings, runtime.manager.bm25_settings)
    finally:
        if shared:resources.close()
        else:resources.clear()


def test_failed_update_preserves_current_query_version(runtime_job, monkeypatch):
    from naiyue_rag.serving import RetrievalService
    runtime, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)
        original = service.query('feature_x')
        from naiyue_rag.encoding import OpenAICompatibleEmbedding
        def fail(*args, **kwargs):raise OSError('synthetic provider unavailable')
        source = next(Path(cfg.knowledge_base_root).rglob('*.md'))
        source.write_text(source.read_text() + '\nChanged content.\n')
        with monkeypatch.context() as patch:
            patch.setattr(OpenAICompatibleEmbedding, 'embed', fail)
            from naiyue_rag.core.errors import IngestionJobError
            with pytest.raises(IngestionJobError):service.ingest(expected_revision=1)
        result = service.query('feature_x')
        assert result['active'] == original['active'] and result['evidence'] == original['evidence']


@pytest.mark.parametrize("shared", [False, True])
def test_native_cache_holds_version_until_disposed(runtime_job, shared):
    from naiyue_rag.serving.resources import VersionResources
    from naiyue_rag.storage.version_lock import storage_lock, VersionBusy

    runtime, _, _ = runtime_job
    runtime.ingest(expected_revision=0)
    catalog = runtime.manager.catalog
    uid = catalog.read().version.version_id
    if shared:
        resources = VersionResources()
        with resources.lease(runtime.manager):
            pass
    else:
        resources = runtime._resources
        runtime.query("feature_x")
    try:
        with pytest.raises(VersionBusy), storage_lock(catalog, uid, exclusive=True, blocking=False):
            pytest.fail("collection could remove a cached version")
    finally:
        resources.close() if shared else resources.clear()
    with storage_lock(catalog, uid, exclusive=True, blocking=False):
        pass


def test_gc_cannot_interleave_with_candidate_build(runtime_job, monkeypatch):
    from naiyue_rag.ingestion.pipeline import IngestionPipeline
    from naiyue_rag.storage.version_lock import storage_lock, VersionBusy

    runtime, _, _ = runtime_job
    original = IngestionPipeline._build_candidate
    observed = []

    def checked_build(pipeline, *args, **kwargs):
        with pytest.raises(VersionBusy), storage_lock(pipeline.manager.catalog, "build", exclusive=True, blocking=False):
            pytest.fail("collection could remove candidate components")
        observed.append(True)
        return original(pipeline, *args, **kwargs)

    monkeypatch.setattr(IngestionPipeline, "_build_candidate", checked_build)
    runtime.ingest(expected_revision=0)
    assert observed == [True]


@pytest.mark.parametrize("operation", ["ingest", "remove"])
def test_unavailable_writer_guard_keeps_ingestion_error_contract(runtime_job, monkeypatch, operation):
    from naiyue_rag.core.errors import IngestionJobError, StorageError
    from naiyue_rag.ingestion import pipeline

    runtime, _, _ = runtime_job
    runtime.ingest(expected_revision=0)

    def unavailable(*args):
        raise StorageError("catalog_path_invalid")

    monkeypatch.setattr(pipeline, "storage_lock", unavailable)
    with pytest.raises(IngestionJobError) as caught:
        if operation == "ingest":
            runtime.ingest(expected_revision=1)
        else:
            runtime.remove("doc-" + "0" * 64, expected_revision=1)
    assert (caught.value.stage, caught.value.code) == ("select", "catalog_path_invalid")


@pytest.mark.parametrize("entry", ["prepare", "hybrid", "pipeline"])
def test_direct_retrieval_keeps_version_until_last_read(runtime_job, monkeypatch, entry):
    from naiyue_rag.runtime import ApplicationRuntime
    from naiyue_rag.storage.version_retention import prune_versions

    runtime, _, settings = runtime_job
    first = runtime.ingest(expected_revision=0)
    pipeline = runtime._query_pipeline()

    def publish_and_prune(original):
        def wrapped(*args, **kwargs):
            source = next(Path(settings.knowledge_base_root).glob("*.md"))
            source.write_text(source.read_text() + "\nNew requirement\n")
            with ApplicationRuntime(settings) as writer:
                assert writer.ingest(expected_revision=1)["active"]["revision"] == 2
                assert prune_versions(writer.manager.catalog, 1) == 1
            return original(*args, **kwargs)
        return wrapped

    if entry in ("prepare", "hybrid"):
        encoder = pipeline.search.pipeline.query_encoder
        monkeypatch.setattr(encoder, "encode", publish_and_prune(encoder.encode))
        if entry == "prepare":
            assert pipeline.search.pipeline.prepare("feature_x").active.revision == 1
        else:
            assert pipeline.search.search("feature_x").prepared.active.revision == 1
    else:
        monkeypatch.setattr(pipeline.builder, "build", publish_and_prune(pipeline.builder.build))
        assert pipeline.query("feature_x")["active"] == first["active"]

    assert prune_versions(runtime.manager.catalog, 1) == 0
