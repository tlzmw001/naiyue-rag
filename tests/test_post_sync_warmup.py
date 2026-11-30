"""Version-pinned post-sync probes use the host's actual retrieval scheduler."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import replace
from threading import Event
from types import SimpleNamespace

import pytest

from naiyue_rag.core.candidate_trace import candidate_sink, stage_observer
from naiyue_rag.core.git_sync_settings import GitSyncSettings
from naiyue_rag.serving import RetrievalService
from naiyue_rag.serving.control import RetrievalError
from test_application_runtime import native_query, offline, runtime_job, safe_ambient
from test_model_registry import settings_at


def test_published_and_unchanged_sync_execute_one_real_query_without_business_trace(runtime_job, tmp_path):
    writer, seen, settings = runtime_job
    git = GitSyncSettings(str(tmp_path), "origin", "main", ".")
    with RetrievalService(replace(settings, git_sync=git)) as service:
        service.start_warmup("http")
        service._warmup.thread.join(10)
        assert service.warmup_status()["state"] == "empty"
        current = writer.ingest(expected_revision=0)["active"]
        receipt = dict(revision=current["revision"], bundle_id=current["version"]["bundle_id"], job_id="first")
        seen.clear()
        stages, candidates = [], {}
        recording = stage_observer.set(lambda *args: stages.append(args))
        capture = candidate_sink.set(candidates)
        try:
            for job_id in ("published", "unchanged"):
                seen.clear()
                assert service._warm_after_sync(receipt | {"job_id": job_id}, Event()) == "warmed"
                assert sum(url.endswith("/embeddings") for url, _ in seen) == 1
                assert sum(url.endswith("/completions") for url, _ in seen) == 1
                assert service.warmup_status()["prepared_revision"] == current["revision"]
        finally:
            stage_observer.reset(recording)
            candidate_sink.reset(capture)
        assert not stages and not candidates


def test_sync_during_ready_commit_merges_new_index_and_keeps_existing_slots(tmp_path, monkeypatch):
    versions = [SimpleNamespace(revision=i, version=SimpleNamespace(
        document_count=1, chunk_count=1, bundle_id=str(i))) for i in (1, 2)]
    active = [versions[0]]
    stable_checked, release, notified = Event(), Event(), Event()
    loaded, slots, probes = [], [], []
    git = GitSyncSettings(str(tmp_path), "origin", "main", ".")
    with RetrievalService(replace(settings_at(tmp_path), git_sync=git)) as service:
        engine = service._engine
        monkeypatch.setattr(engine, "read_active", lambda: active[0])
        monkeypatch.setattr(engine, "prepare_index", lambda v: (loaded.append(v.revision), nullcontext())[1])
        monkeypatch.setattr(engine, "prepare_slot", slots.append)

        def verify(version):
            if version == versions[0]:
                stable_checked.set()
                assert release.wait(10)
            return True

        def execute(slot, control, query, **params):
            probes.append((query, params["expected_revision"]))

        monkeypatch.setattr(engine, "prepared_index_is_current", verify)
        monkeypatch.setattr(service._scheduler, "_execute", execute)
        service.start_warmup("mcp")
        with ThreadPoolExecutor() as pool:
            try:
                assert stable_checked.wait(5)
                active[0] = versions[1]
                original = service._warmup.start

                def mark_start(*args, **kwargs):
                    result = original(*args, **kwargs)
                    notified.set()
                    return result

                monkeypatch.setattr(service._warmup, "start", mark_start)
                job = pool.submit(service._warm_after_sync, dict(job_id="x", revision=2, bundle_id="2"), Event())
                assert notified.wait(5)
            finally:
                release.set()
            assert job.result(10) == "warmed"
        assert service.warmup_status()["prepared_revision"] == 2
        assert loaded == [1, 2] and slots == [0, 1]
        assert probes == [(service.settings.git_sync.warmup_query, 2)]


def test_stopping_sync_probe_releases_caller_while_native_call_finishes(tmp_path, monkeypatch):
    active = SimpleNamespace(revision=1, version=SimpleNamespace(document_count=1, chunk_count=1, bundle_id="b"))
    git = GitSyncSettings(str(tmp_path), "origin", "main", ".")
    entered, release, stop = Event(), Event(), Event()
    with RetrievalService(replace(settings_at(tmp_path), git_sync=git)) as service:
        monkeypatch.setattr(service._engine, "read_active", lambda: active)
        monkeypatch.setattr(service._engine, "prepare_index", lambda _: nullcontext())
        monkeypatch.setattr(service._engine, "prepare_slot", lambda _: None)
        monkeypatch.setattr(service._engine, "prepared_index_is_current", lambda _: True)

        def execute(slot, control, *args, **kwargs):
            entered.set()
            assert release.wait(10)
            control.check()

        monkeypatch.setattr(service._scheduler, "_execute", execute)
        service.start_warmup("http")
        with ThreadPoolExecutor() as pool:
            pending = pool.submit(service._warm_after_sync, dict(job_id="a", revision=1, bundle_id="b"), stop)
            try:
                assert entered.wait(5)
                stop.set()
                with pytest.raises(RetrievalError, match="retrieval_cancelled"):
                    pending.result(5)
                assert service.status()["draining"] == 1
            finally:
                release.set()


def test_warmup_retries_an_index_replaced_during_pin_acquisition(tmp_path):
    from unittest.mock import Mock

    from naiyue_rag.core.application_settings import WarmupSettings
    from naiyue_rag.core.errors import StorageError
    from naiyue_rag.serving.warmup import StartupWarmup

    versions = [SimpleNamespace(revision=i, version=SimpleNamespace(document_count=1, chunk_count=1))
                for i in (1, 2)]
    engine = Mock()
    engine.read_active.side_effect = versions
    engine.prepare_index.side_effect = [StorageError("catalog_revision_conflict"), nullcontext()]
    engine.prepared_index_is_current.return_value = True
    warmup = StartupWarmup(WarmupSettings(), tmp_path, "http", "fixture", 1)
    warmup.start(engine)
    warmup.thread.join(10)
    assert warmup.snapshot()["prepared_revision"] == 2


def test_ready_service_prepares_new_revision_once_and_skips_empty_or_stale_receipts(tmp_path, monkeypatch):
    def version(revision, chunks):
        return SimpleNamespace(revision=revision, version=SimpleNamespace(
            document_count=1, chunk_count=chunks, bundle_id=str(revision)))

    active = [version(1, 3)]
    git = GitSyncSettings(str(tmp_path), "origin", "main", ".", warmup_query="自定义预热词")
    loads, prepared, probes = [], [], []
    with RetrievalService(replace(settings_at(tmp_path), git_sync=git)) as service:
        def index(value):
            loads.append(value.revision)
            return nullcontext()

        def execute(slot, control, query, **kwargs):
            probes.append((query, kwargs["expected_revision"]))
            raise RetrievalError("retrieval_timeout")

        monkeypatch.setattr(service._engine, "read_active", lambda: active[0])
        monkeypatch.setattr(service._engine, "prepare_index", index)
        monkeypatch.setattr(service._engine, "prepare_slot", prepared.append)
        monkeypatch.setattr(service._engine, "prepared_index_is_current", lambda _: True)
        monkeypatch.setattr(service._scheduler, "_execute", execute)
        service.start_warmup("http")
        service._warmup.thread.join(10)
        assert service.warmup_status()["prepared_revision"] == 1

        active[0] = version(2, 1)
        stale = dict(job_id="superseded", revision=1, bundle_id="1")
        assert service._warm_after_sync(stale, Event()) == "superseded"
        receipt = dict(job_id="published", revision=2, bundle_id="2")
        with pytest.raises(RetrievalError, match="retrieval_timeout"):
            service._warm_after_sync(receipt, Event())
        assert service.warmup_status()["prepared_revision"] == 2

        active[0] = version(3, 0)
        assert service._warm_after_sync(dict(job_id="empty", revision=3, bundle_id="3"), Event()) == "skipped_empty"
        assert loads == [1, 2, 3] and prepared == [0, 1]
        assert probes == [("自定义预热词", 2)]


def test_git_sync_prewarms_and_reclaims_old_physical_index_without_user_query(runtime_job, tmp_path, monkeypatch):
    import asyncio
    import json
    from queue import Queue
    import time

    import httpx
    from naiyue_rag.serving import git_maintenance
    from test_git_sync import _finished
    from test_git_sync_ingestion import newer, repository
    from test_version_retention import paths, registered

    writer, seen, settings = runtime_job
    catalog = writer.manager.catalog
    author, checkout = repository(tmp_path)
    git = GitSyncSettings(str(checkout), "origin", "main", "docs",
                          keep_versions=1, warmup_query="feature_x automatic probe")
    calls = Queue()
    handle = httpx.MockTransport.handle_request

    def observe_embedding(transport, request):
        response = handle(transport, request)
        if request.url.path.endswith("/embeddings"):
            inputs = json.loads(request.content)["input"]
            if any(git.warmup_query in value for value in inputs):
                calls.put(inputs)
        return response

    monkeypatch.setattr(httpx.MockTransport, "handle_request", observe_embedding)
    # Exercise the same deferred cleanup path when a probe has the previous version pinned.
    monkeypatch.setattr(git_maintenance, "POLL_SECONDS", 0.1)
    monkeypatch.setattr(git_maintenance, "RETRY_SECONDS", 0.2)

    async def run():
        with RetrievalService(replace(settings, git_sync=git)) as service:
            service.start_warmup("mcp")
            async with service.open_git_sync() as sync:
                versions = []
                for revision in (1, 2):
                    if revision == 2:
                        (author / "docs" / "one.md").write_text("# Change\n\nfeature_x changed requirement\n")
                        newer(author, "change a requirement")
                    job_id = sync.request_sync()["job_id"]
                    completed = _finished(sync, job_id, timeout=60)
                    assert completed["state"] == "succeeded" and completed["revision"] == revision, completed
                    assert len(calls.get(timeout=60)) == 1
                    deadline = time.monotonic() + 60
                    while time.monotonic() < deadline:
                        with sync.store.transaction(write=False) as db:
                            pruned = sync.store.get(db, "prune_completed")
                        if pruned == {"job_id": job_id, "keep_versions": 1} and service.status()["executing"] == 0:
                            break
                        await asyncio.sleep(0.05)
                    else:
                        pytest.fail(f"maintenance did not drain for revision {revision}")
                    assert service.warmup_status()["prepared_revision"] == revision
                    assert sum(path.endswith("/completions") for path, _ in seen) == revision
                    current = catalog.read().version
                    versions.append(current)
                    assert registered(catalog) == {current.version_id}
                    assert all(next(path.iterdir(), None) is not None for path in paths(catalog, current))
                assert not calls.qsize()
                assert all(not path.exists() for path in paths(catalog, versions[0]))
                assert not list((catalog.path.parent / ".retired-index-components").iterdir())

    asyncio.run(run())


def test_first_online_query_after_external_publication_gets_warming_without_audit_on_user_slot(tmp_path, monkeypatch):
    import asyncio
    from naiyue_rag.core.errors import StorageError

    versions = [SimpleNamespace(revision=i, version=SimpleNamespace(
        document_count=1, chunk_count=1, bundle_id=str(i))) for i in (1, 2)]
    current = [versions[0]]
    blocked, release = Event(), Event()
    git = GitSyncSettings(str(tmp_path), "origin", "main", "docs")
    with RetrievalService(replace(settings_at(tmp_path), git_sync=git)) as service:
        engine = service._engine
        def prepare(version):
            if version == versions[1]:
                blocked.set()
                assert release.wait(10)
            return nullcontext()

        def read_active():
            if current[0] == "busy":
                raise StorageError("catalog_busy")
            return current[0]

        monkeypatch.setattr(engine, "read_active", read_active)
        monkeypatch.setattr(engine, "prepare_index", prepare)
        monkeypatch.setattr(engine, "prepare_slot", lambda _: None)
        monkeypatch.setattr(engine, "prepared_index_is_current", lambda v: v == current[0])
        monkeypatch.setattr(service._scheduler, "_execute", lambda *a, **k: pytest.fail("user query started"))
        service.start_warmup("mcp")
        service._warmup.thread.join(10)
        assert service.warmup_status()["prepared_revision"] == 1
        current[0] = "busy"
        with pytest.raises(StorageError, match="catalog_busy"):
            asyncio.run(service.require_ready())
        current[0] = versions[1]
        try:
            with pytest.raises(RetrievalError, match="retrieval_warming_up"):
                asyncio.run(service._submit_online(query="a real question"))
            assert blocked.wait(5)
            assert service.status()["executing"] == 0 and service.status()["queued"] == 0
        finally:
            release.set()
        service._warmup.thread.join(10)
        assert service.warmup_status()["prepared_revision"] == 2


def test_queued_online_request_returns_retry_after_version_changes(runtime_job, tmp_path, monkeypatch):
    import asyncio
    from pathlib import Path
    from threading import current_thread

    writer, _, settings = runtime_job
    writer.ingest(expected_revision=0)
    git = GitSyncSettings(str(tmp_path), "origin", "main", ".")
    settings = replace(settings, git_sync=git,
                       retrieval=replace(settings.retrieval, max_concurrent_queries=1))
    occupied, release, warming, finish = Event(), Event(), Event(), Event()
    with RetrievalService(settings) as service:
        service.start_warmup("http")
        service._warmup.thread.join(10)
        assert service.warmup_status()["prepared_revision"] == 1
        execute = service._scheduler._execute
        prepare = service._engine._resources._create

        def occupy(slot, control, query, **kwargs):
            if query == "occupy":
                occupied.set()
                assert release.wait(15)
                return {}
            return execute(slot, control, query, **kwargs)

        def blocked_prepare(manager, active):
            assert active.revision == 2
            assert current_thread().name == "nyr-warmup-http"
            warming.set()
            assert finish.wait(15)
            return prepare(manager, active)

        monkeypatch.setattr(service._scheduler, "_execute", occupy)
        monkeypatch.setattr(service._engine._resources, "_create", blocked_prepare)
        service.submit("occupy")
        try:
            assert occupied.wait(10)
            handle = asyncio.run(service._submit_online(query="feature_x"))
            assert handle.status()["state"] == "queued"
            path = next(Path(settings.knowledge_base_root).glob("*.md"))
            path.write_text(path.read_text() + "\nAdditional requirement\n")
            writer.ingest(expected_revision=1)
            release.set()
            with pytest.raises(RetrievalError, match="retrieval_warming_up") as error:
                handle.result(10)
            assert error.value.detail["retry_after_seconds"] > 0
            assert warming.wait(10)
        finally:
            release.set()
            finish.set()
