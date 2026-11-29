import asyncio

from starlette.testclient import TestClient

from naiyue_rag.core.trace_settings import TraceSettings
from naiyue_rag.trace.writer import TraceWriter
from test_application_settings import configuration, load, write


def test_readonly_replay_from_existing_archive(tmp_path):
    from naiyue_rag.monitor.app import create_monitor_app

    settings = load(write(tmp_path / "config.yaml"))
    path = settings.trace.path_at(settings.data_root)

    async def record():
        async with TraceWriter(path, TraceSettings()) as writer:
            task = writer.start("historical", "旧用例", "历史需求")
            search = task.observe("search_start", parent="root")
            task.observe("rerank_output", parent=search, state="skipped")
            assert await task.finish("completed", {"answer": "TC-05"}) == "complete"

    asyncio.run(record())
    before = path.read_bytes()
    with TestClient(create_monitor_app(settings)) as client:
        assert client.get("/traces/historical").status_code == 200
        assert client.get("/assets/monitor.js").status_code == 200
        assert client.get("/api/traces?task_id=missing").json()["items"] == []
        assert client.get("/api/traces").json()["items"][0]["task_id"] == "historical"
        detail = client.get("/api/traces/historical")
        assert detail.headers["cache-control"] == "no-store"
        assert "历史需求" not in detail.text
        assert client.get("/api/traces/historical?limit=1").json()["pinned"][-1]["kind"] == "task_finish"
        search = next(event for event in detail.json()["events"] if event["kind"] == "search_start")
        rank = client.get(f"/api/traces/historical/searches/{search['event_id']}/ranks").json()
        assert rank["items"][3]["state"] == "skipped"
        assert client.get("/api/traces?cursor=malformed").status_code == 400
        assert client.get("/api/traces?limit=bad").status_code == 400
        ref = next(ref for event in detail.json()["events"] for ref in event["refs"] if ref["role"] == "attachment")
        url = f"/api/traces/historical/events/{ref['event_id']}/payloads/attachment/{ref['ordinal']}"
        assert client.get(url).json()["text"] == "历史需求"
        assert client.get(url.replace("/historical/", "/missing/")).status_code == 404
        assert client.post("/api/traces/historical").status_code == 405
    assert path.read_bytes() == before


def test_monitor_and_agent_partial_configuration(tmp_path):
    raw = configuration()
    raw.update(agent={"model_calls": 2}, monitoring={"port": 8766})
    config = tmp_path / "config.yaml"
    settings = load(write(config, raw))
    assert settings.agent.model_calls == 2
    assert settings.agent.parameters()["timeout_seconds"] == 180
    assert settings.agent.parameters(legacy_timeout=90)["timeout_seconds"] == 90
    assert settings.monitoring.port == 8766
    assert load(write(config, settings.to_dict())).agent == settings.agent


def test_mcp_attempts_and_nearest_rank(tmp_path):
    from naiyue_rag.monitor.runtime import Monitor, RuntimeReader

    config = configuration()
    config["monitoring"] = {"enabled": True}
    settings = load(write(tmp_path / "config.yaml", config))
    with Monitor(settings, "chat", lambda: {"executing": 0}) as monitor:
        for index in range(1, 21):
            attempt_id, created, _ = monitor.start(str(index))
            monitor.finish(attempt_id, str(index), created, index * 1000, "success", None,
                           {"task_id": "t", "archive_status": "pending"})
    reader = RuntimeReader(settings)
    data = reader.overview()
    assert data["counts"] == {"success": 20}
    assert data["percentiles"] == {"p50": 10000, "p95": 19000, "p99": 20000}
    assert reader.attempts(limit=2)["next_cursor"]


def test_monitor_observes_mcp_outcome_and_keeps_it_queryable(tmp_path):
    from contextlib import asynccontextmanager

    from naiyue_rag.agent.mcp import create_mcp_app
    from naiyue_rag.monitor.runtime import Monitor, RuntimeReader
    from test_knowledge_mcp import Agent, TOKEN

    settings = load(write(tmp_path / "config.yaml"))

    @asynccontextmanager
    async def host():
        yield Agent(), "disabled"

    app = create_mcp_app(host, token=TOKEN, max_request_bytes=65536,
                         monitor_factory=lambda _: Monitor(settings, "chat", lambda: {}))
    headers = {"Authorization": "Bearer " + TOKEN, "Accept": "application/json,text/event-stream"}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        for n, question in enumerate(("accepted", "timed-out", "invalid-tool-response")):
            result = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": n,
                "method": "tools/call", "params": {"name": "investigate_knowledge", "arguments": {"question": question}}})
            assert result.status_code == 200
    reader = RuntimeReader(settings)
    rows = reader.attempts()["items"]
    assert {row["status"] for row in rows} == {"success", "timeout", "failed"}
    assert all(row["task_id"] == "fixture-task" for row in rows)


def test_overview_counts_rejections_without_using_their_latency(tmp_path):
    from naiyue_rag.monitor.runtime import Monitor, RuntimeReader

    settings = load(write(tmp_path / "config.yaml"))
    with Monitor(settings, "chat", lambda: {}) as monitor:
        for n in range(100):
            request_id = str(n)
            identity, started, _ = monitor.start(request_id)
            monitor.finish(identity, request_id, started, 1 if n else 5000,
                           "rejected" if n else "success", None, {} if n else {"task_id": "accepted"})
    result = RuntimeReader(settings).overview()
    assert result["counts"] == {"success": 1, "rejected": 99}
    assert result["sample_count"] == 1
    assert result["percentiles"] == {"p50": 5000, "p95": 5000, "p99": 5000}
    assert [b["p95_ms"] for b in result["buckets"] if b["p95_ms"] is not None] == [5000]


def test_live_overview_marks_only_unsampled_tail_unknown(tmp_path, monkeypatch):
    import sqlite3

    from naiyue_rag.monitor import runtime

    settings = load(write(tmp_path / "config.yaml"))
    fixed = runtime.now_us()
    with runtime.Monitor(settings, "chat", lambda: {}) as monitor:
        pass
    reader = runtime.RuntimeReader(settings)
    with sqlite3.connect(reader.path) as db:
        db.execute("DELETE FROM samples")
        db.execute("UPDATE instances SET closed_us=NULL,period=10")
        db.executemany("INSERT INTO samples VALUES(?,?,?,0)", [
            (monitor.instance, fixed - n * 1_000_000, "{}") for n in range(2, 3630, 10)
        ])
    monkeypatch.setattr(runtime, "now_us", lambda: fixed)
    result = reader.overview()
    assert result["coverage"] == "partial"
    assert result["covered_to_us"] == fixed - 2_000_000
    assert [b["counts"] for b in result["buckets"]] == [{}] * 11 + [None]


def test_attempt_cursor_keeps_original_window(tmp_path, monkeypatch):
    from naiyue_rag.monitor import runtime

    settings = load(write(tmp_path / "config.yaml"))
    fixed = runtime.now_us()
    monkeypatch.setattr(runtime, "now_us", lambda: fixed - 3599_000_000)
    with runtime.Monitor(settings, "chat", lambda: {}) as monitor:
        for request_id in ("first", "second"):
            identity, started, _ = monitor.start(request_id)
            monitor.finish(identity, request_id, started, 1, "success", None, {"task_id": request_id})
    monkeypatch.setattr(runtime, "now_us", lambda: fixed)
    reader = runtime.RuntimeReader(settings)
    first = reader.attempts(limit=1)
    monkeypatch.setattr(runtime, "now_us", lambda: fixed + 2_000_000)
    second = reader.attempts(limit=1, raw_cursor=first["next_cursor"])
    assert len(second["items"]) == 1
    assert second["items"][0]["attempt_id"] != first["items"][0]["attempt_id"]
    assert (second["from_us"], second["to_us"]) == (first["from_us"], first["to_us"])


def test_accepted_attempt_can_be_recovered_before_terminal_record(tmp_path):
    from naiyue_rag.monitor.runtime import Monitor, RuntimeReader

    settings = load(write(tmp_path / "config.yaml"))
    with Monitor(settings, "chat", lambda: {}) as monitor:
        identity, started, _ = monitor.start("request")
        monitor.accept(identity, "request", started, "task")
    reader = RuntimeReader(settings)
    row, = reader.attempts(task_id="task")["items"]
    assert row["attempt_id"] == identity
    assert row["ended_us"] is None


def test_trace_list_cursor_freezes_window_and_rejects_changed_filters(tmp_path, monkeypatch):
    from naiyue_rag.monitor import history
    from naiyue_rag.monitor.app import create_monitor_app

    settings = load(write(tmp_path / "config.yaml"))

    async def record():
        async with TraceWriter(settings.trace.path_at(settings.data_root), settings.trace) as writer:
            for task_id in ("one", "two"):
                task = writer.start(task_id, "question", "")
                assert await task.finish("completed", {"answer": "done"}) == "complete"

    asyncio.run(record())
    with TestClient(create_monitor_app(settings)) as client:
        first = client.get("/api/traces", params={"limit": 1}).json()
        monkeypatch.setattr(history, "now_us", lambda: first["to_us"] + 20_000_000)
        params = {"limit": 1, "cursor": first["next_cursor"]}
        second = client.get("/api/traces", params=params).json()
        assert second["items"][0]["task_id"] != first["items"][0]["task_id"]
        assert (second["from_us"], second["to_us"]) == (first["from_us"], first["to_us"])
        assert client.get("/api/traces", params=params | {"status": "failed"}).status_code == 400
        assert client.get("/api/traces", params=params | {
            "from_us": first["from_us"] + 1, "to_us": first["to_us"],
        }).status_code == 400
