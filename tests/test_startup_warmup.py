import pytest

from naiyue_rag.core.application_settings import WarmupSettings
from naiyue_rag.serving.warmup import StartupWarmup, warmup_error


def test_initial_estimate_and_overrun(tmp_path, monkeypatch):
    import naiyue_rag.serving.warmup as module

    now = [100.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    warmup = StartupWarmup(WarmupSettings(), tmp_path, "mcp", "identity", 2)
    warmup.begin()
    now[0] += 480
    assert warmup.snapshot()["retry_after_seconds"] == 720
    now[0] += 720
    snapshot = warmup.snapshot()
    assert snapshot["estimated_remaining_seconds"] is None
    assert snapshot["retry_after_seconds"] == 300
    assert warmup_error(snapshot)["code"] == "retrieval_warming_up"


@pytest.mark.parametrize("options", [
    {"enabled": 1}, {"initial_estimate_seconds": 0}, {"initial_estimate_seconds": True},
])
def test_invalid_warmup_configuration(options):
    with pytest.raises(ValueError):
        WarmupSettings(**options)


def test_http_rejects_batch_during_warmup_without_queue(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from naiyue_rag.serving.engine import RetrievalEngine
    from test_local_service import auth, client_for
    from test_model_registry import settings_at

    blocked, release = Event(), Event()

    def read_active(self):
        blocked.set()
        assert release.wait(20)
        return None

    monkeypatch.setattr(RetrievalEngine, "read_active", read_active)
    cfg = settings_at(tmp_path)
    with client_for(cfg, start_warmup=True) as client:
        try:
            assert blocked.wait(5)
            headers = auth(cfg)
            assert client.get("/v1/health", headers=headers).status_code == 200
            invalid = client.post("/v1/query", headers=headers, json={
                "query": "test", "scope_document_ids": ["invalid scope id"],
            })
            assert invalid.status_code == 422
            assert invalid.json()["error"]["code"] == "query_invalid_scope"
            with ThreadPoolExecutor(max_workers=30) as executor:
                requests = [executor.submit(client.post, "/v1/query", headers=headers,
                                            json={"query": "test"}) for _ in range(30)]
                for request in requests:
                    response = request.result(timeout=10)
                    assert response.status_code == 503
                    detail = response.json()["error"]
                    assert detail["code"] == "retrieval_warming_up"
                    assert response.headers["Retry-After"] == str(detail["retry_after_seconds"])
            status = client.get("/v1/status", headers=headers).json()
            assert status == {"closed": False, "executing": 0, "queued": 0, "draining": 0}
            extended = client.get("/v1/status?include=warmup", headers=headers).json()
            assert extended["warmup"]["state"] == "warming"
            assert extended["warmup"]["slots_total"] == 2
        finally:
            release.set()


def test_shared_index_and_all_slots_prepared_before_ready(tmp_path):
    from contextlib import contextmanager
    from threading import Event
    from types import SimpleNamespace

    blocked, release = Event(), Event()
    active = SimpleNamespace(revision=3, version=SimpleNamespace(document_count=10, chunk_count=50))
    operations = []

    class Engine:
        def read_active(self):
            return active

        @contextmanager
        def prepare_index(self, value):
            assert value == active
            operations.append("index")
            yield

        def prepare_slot(self, slot):
            operations.append(slot)
            if slot == 1:
                blocked.set()
                assert release.wait(10)

        def prepared_index_is_current(self, value):
            return value == active

    warmup = StartupWarmup(WarmupSettings(), tmp_path, "mcp", "identity", 2)
    engine = Engine()
    warmup.start(engine)
    try:
        assert blocked.wait(5)
        warmup.start(engine)
        assert warmup.snapshot()["state"] == "warming"
        assert warmup.snapshot()["slots_ready"] == 1
    finally:
        release.set()
        warmup.thread.join(10)
    assert operations == ["index", 0, 1]
    assert warmup.snapshot()["state"] == "ready"
    assert warmup.snapshot()["prepared_revision"] == 3
    assert warmup._read_sample(active)["slots"] == 2
    warmup.path.write_text("{")
    assert warmup._read_sample(active) is None


def test_shutdown_during_native_warmup_defers_resource_close(tmp_path, monkeypatch):
    from dataclasses import replace
    from threading import Event
    from unittest.mock import patch

    from naiyue_rag.serving import RetrievalService
    from naiyue_rag.serving.control import RetrievalError
    from test_model_registry import settings_at

    cfg = settings_at(tmp_path)
    cfg = replace(cfg, retrieval=replace(cfg.retrieval, shutdown_timeout_seconds=0.1))
    service = RetrievalService(cfg)
    entered, release, cleaned = Event(), Event(), Event()

    def read_active():
        entered.set()
        assert release.wait(10)

    def close_engine(**kwargs):
        assert release.is_set()
        cleaned.set()

    monkeypatch.setattr(service._engine, "read_active", read_active)
    with patch.object(service._engine, "close", side_effect=close_engine) as close:
        service.start_warmup("http")
        try:
            assert entered.wait(5)
            with pytest.raises(RetrievalError, match="retrieval_shutdown_timeout"):
                service.close()
            close.assert_not_called()
            assert service.warmup_status()["state"] == "stopping"
        finally:
            release.set()
        assert cleaned.wait(5)
        service.close()
        close.assert_called_once()


def test_failed_warmup_recovers_only_after_a_new_version(tmp_path):
    from contextlib import contextmanager
    from types import SimpleNamespace
    from naiyue_rag.core.errors import StorageError

    def version(revision):
        return SimpleNamespace(revision=revision, version=SimpleNamespace(document_count=1, chunk_count=2))

    class Engine:
        active = version(1)
        loads = 0

        def read_active(self):
            return self.active

        @contextmanager
        def prepare_index(self, active):
            self.loads += 1
            if active.revision == 1:
                raise StorageError("bundle_integrity_failed")
            yield

        def prepare_slot(self, slot):
            pass

        def prepared_index_is_current(self, value):
            return value == self.active

    warmup = StartupWarmup(WarmupSettings(), tmp_path, "mcp", "identity", 2)
    engine = Engine()
    warmup.start(engine)
    warmup.thread.join(5)
    assert warmup.snapshot()["cause_code"] == "bundle_integrity_failed"
    warmup.start(engine, observed_state="failed", active=engine.active)
    assert engine.loads == 1
    engine.active = version(2)
    warmup.start(engine, observed_state="failed", active=engine.active)
    warmup.thread.join(5)
    assert warmup.snapshot()["prepared_revision"] == 2


def test_switching_version_reuses_slots_and_does_not_save_mixed_sample(tmp_path):
    from contextlib import contextmanager
    from types import SimpleNamespace

    versions = [SimpleNamespace(revision=i, version=SimpleNamespace(document_count=1, chunk_count=2))
                for i in (1, 2)]

    class Engine:
        active = versions[0]
        loaded = []
        slots = []

        def read_active(self):
            return self.active

        @contextmanager
        def prepare_index(self, active):
            self.loaded.append(active.revision)
            yield

        def prepare_slot(self, slot):
            self.slots.append(slot)
            self.active = versions[1]

        def prepared_index_is_current(self, value):
            return value == self.active

    warmup = StartupWarmup(WarmupSettings(), tmp_path, "http", "identity", 2)
    engine = Engine()
    warmup.start(engine)
    warmup.thread.join(5)
    assert warmup.snapshot()["prepared_revision"] == 2
    assert engine.loaded == [1, 2] and engine.slots == [0, 1]
    assert not warmup.path.exists()


def test_local_client_carries_retry_seconds_to_cli(tmp_path, monkeypatch, capsys):
    import httpx
    from naiyue_rag.cli import _display_error
    from naiyue_rag.local_client import LocalClient, LocalServiceError
    from test_model_registry import settings_at

    def answer(request):
        return httpx.Response(503, headers={"Retry-After": "720"}, json={"error": {
            "code": "retrieval_warming_up", "retry_after_seconds": 720, "estimated_remaining_seconds": 720}})

    original_client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: original_client(
        transport=httpx.MockTransport(answer), **kw))
    with LocalClient(settings_at(tmp_path)) as client:
        with pytest.raises(LocalServiceError, match="retrieval_warming_up") as caught:
            client.request("query", {"query": "example"})
    _display_error(caught.value.code, caught.value.detail)
    assert "预计还需 12 分钟" in capsys.readouterr().out


def test_history_estimates_current_and_later_phases(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import naiyue_rag.serving.warmup as module

    active = SimpleNamespace(revision=9, version=SimpleNamespace(document_count=100, chunk_count=500))
    warmup = StartupWarmup(WarmupSettings(), tmp_path, "http", "identity", 2)
    warmup._write_sample(active, 300, [60, 90], 451)
    now = [100.0]
    monkeypatch.setattr(module.time, "monotonic", lambda: now[0])
    warmup.begin()
    warmup.history = warmup._read_sample(active)
    now[0] += 50
    assert warmup.snapshot()["estimated_remaining_seconds"] == 400
    warmup.stage, warmup.phase_started = "slots", now[0]
    now[0] += 10
    assert warmup.snapshot()["estimated_remaining_seconds"] == 140


def test_first_publication_does_not_unpin_an_admitted_empty_lookup(tmp_path, monkeypatch):
    import asyncio
    from types import SimpleNamespace

    from naiyue_rag.serving import RetrievalService
    from naiyue_rag.serving.warmup import pin_empty
    from test_model_registry import settings_at

    monkeypatch.setenv("SYNTHETIC_RERANK_KEY", "synthetic-test-key")
    with RetrievalService(settings_at(tmp_path)) as service:
        service.start_warmup("http")
        service._warmup.thread.join(5)
        assert service.warmup_status()["state"] == "empty"
        empty = asyncio.run(service.require_ready())
        assert empty is True

        slot = service._engine._slots[0]
        catalog = slot.manager.catalog
        monkeypatch.setattr(catalog, "read", lambda: pytest.fail("an admitted empty lookup reread the catalog"))
        token = pin_empty.set(empty)
        try:
            outcome = service.query("feature_x", expected_revision=0)
        finally:
            pin_empty.reset(token)
        assert outcome["status"] == "empty" and outcome["active"] is None and outcome["evidence"] == []

        # A following admission observes first publication and schedules preparation.
        active = SimpleNamespace(revision=1, version=SimpleNamespace(document_count=1, chunk_count=1))
        from contextlib import contextmanager
        from threading import Event
        read_new = Event()

        @contextmanager
        def prepare_index(value):
            assert value is active and read_new.wait(5)
            yield

        monkeypatch.setattr(service._engine, "read_active", lambda: active)
        monkeypatch.setattr(service._engine, "prepare_index", prepare_index)
        monkeypatch.setattr(service._engine, "prepared_index_is_current", lambda _: True)
        try:
            with pytest.raises(ValueError, match="retrieval_warming_up"):
                asyncio.run(service.require_ready())
        finally:
            read_new.set()
        service._warmup.thread.join(5)
        assert service.warmup_status()["prepared_revision"] == 1


def test_http_empty_catalog_read_failure_is_not_an_empty_result(tmp_path, monkeypatch):
    from naiyue_rag.core.errors import StorageError
    from naiyue_rag.serving.engine import RetrievalEngine
    from naiyue_rag.serving.service import RetrievalService
    from test_local_service import auth, client_for
    from test_model_registry import settings_at

    service = RetrievalService(settings_at(tmp_path))
    service.start_warmup("http")
    service._warmup.thread.join(5)
    assert service.warmup_status()["state"] == "empty"

    def fail_read(self):
        raise StorageError("catalog_read_failed")

    monkeypatch.setattr(RetrievalEngine, "read_active", fail_read)
    with client_for(service.settings, start_warmup=True, runtime_factory=lambda _: service) as client:
        response = client.post("/v1/query", headers=auth(service.settings), json={"query": "fixture"})
        assert response.status_code == 422
        assert response.json() == {"error": {"code": "catalog_read_failed"}}


@pytest.mark.parametrize("busy_at", ["read", "prepare", "verify"])
def test_catalog_busy_is_retried_by_background_worker(tmp_path, busy_at):
    from contextlib import nullcontext
    from types import SimpleNamespace
    from unittest.mock import Mock

    from naiyue_rag.core.errors import StorageError

    active = SimpleNamespace(revision=1, version=SimpleNamespace(document_count=1, chunk_count=1))
    engine = Mock()
    engine.read_active.return_value = active
    engine.prepare_index.side_effect = lambda _: nullcontext()
    engine.prepared_index_is_current.return_value = True
    if busy_at == "read":
        engine.read_active.side_effect = [StorageError("catalog_busy"), active]
    if busy_at == "prepare":
        engine.prepare_index.side_effect = [StorageError("catalog_busy"), nullcontext()]
    if busy_at == "verify":
        engine.prepared_index_is_current.side_effect = [StorageError("catalog_busy"), True]
    warmup = StartupWarmup(WarmupSettings(), tmp_path, "http", "fixture", 2)
    warmup.start(engine)
    warmup.thread.join(5)
    assert warmup.snapshot()["prepared_revision"] == 1
    assert [call.args[0] for call in engine.prepare_slot.call_args_list] == [0, 1]


def test_first_publication_during_empty_read_rechecks_without_query(tmp_path, monkeypatch):
    from contextlib import nullcontext
    from threading import Event
    from types import SimpleNamespace

    from naiyue_rag.serving.service import RetrievalService
    from test_model_registry import settings_at

    captured_empty, finish_read = Event(), Event()
    active = SimpleNamespace(revision=1, version=SimpleNamespace(document_count=1, chunk_count=1))
    published = False

    def read_active():
        if published:
            return active
        captured_empty.set()
        assert finish_read.wait(5)
        return None

    with RetrievalService(settings_at(tmp_path)) as service:
        engine = service._engine
        monkeypatch.setattr(engine, "read_active", read_active)
        monkeypatch.setattr(engine, "prepare_index", lambda _: nullcontext())
        monkeypatch.setattr(engine, "prepare_slot", lambda _: None)
        monkeypatch.setattr(engine, "prepared_index_is_current", lambda _: True)
        monkeypatch.setattr(engine, "ingest_git", lambda **_: {"published": True})
        service.start_warmup("http")
        try:
            assert captured_empty.wait(5)
            published = True
            assert service._ingest_git() == {"published": True}
        finally:
            finish_read.set()
        service._warmup.thread.join(5)
        assert service.warmup_status()["prepared_revision"] == 1


def test_shutdown_cancels_catalog_busy_backoff(tmp_path, monkeypatch):
    from threading import Event
    from unittest.mock import Mock

    from naiyue_rag.core.errors import StorageError

    waiting = Event()
    warmup = StartupWarmup(WarmupSettings(), tmp_path, "http", "fixture", 2)
    original_wait = warmup.stop.wait

    def wait_for_stop(delay):
        assert 0 < delay <= 2
        waiting.set()
        return original_wait(10)

    monkeypatch.setattr(warmup.stop, "wait", wait_for_stop)
    engine = Mock()
    engine.read_active.side_effect = StorageError("catalog_busy")
    warmup.start(engine)
    try:
        assert waiting.wait(5)
        assert warmup.snapshot()["state"] == "warming"
    finally:
        worker = warmup.stop_admission()
        worker.join(5)
    assert not worker.is_alive()
    assert warmup.snapshot()["state"] == "stopping"
    engine.read_active.assert_called_once()
