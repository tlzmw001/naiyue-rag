import asyncio
import json
import subprocess
import sys

from naiyue_rag.core.trace_settings import TraceSettings, DAY_US
from naiyue_rag.storage.trace_store import TraceReader, TraceStore
from naiyue_rag.trace.writer import TraceWriter


def test_default_replay_survives_process_and_expires_at_boundary(tmp_path):
    path = tmp_path / "traces" / "traces.sqlite3"
    clock = [100]

    async def record():
        async with TraceWriter(path, TraceSettings(), clock=lambda: clock[0]) as writer:
            task = writer.start("test-task", "校准规则\r\n", "附件")
            assert await task.finish("completed", {"answer": "TC-05"}) == "complete"

    asyncio.run(record())
    script = (
        "import json,sys; from pathlib import Path; "
        "from naiyue_rag.storage.trace_store import TraceReader; "
        "r=TraceReader(Path(sys.argv[1]), clock=lambda:100); "
        "print(json.dumps(r.read_task('test-task'),ensure_ascii=False))"
    )
    result = subprocess.check_output([sys.executable, "-c", script, str(path)], text=True)
    task = json.loads(result)
    assert task["expires_us"] == 100 + 7 * DAY_US
    reader = TraceReader(path, clock=lambda: clock[0])
    root = task["events"][0]
    assert reader.read_payload("test-task", root["refs"][0]) == "附件".encode()
    assert any(reader.read_payload("test-task", ref) == "校准规则\r\n".encode()
               for ref in root["refs"])
    clock[0] = task["expires_us"]
    assert reader.list_tasks()["items"] == []
    with TraceStore(path, clock=lambda: clock[0]) as store:
        assert store.prune_expired(clock[0], 100) == {"tasks": 1, "payloads": 4}


def test_writer_ownership_recovery_and_diagnostics(tmp_path):
    import pytest
    from naiyue_rag.storage.trace_lock import TraceBusy
    from naiyue_rag.validation.trace_export import export_task

    path = tmp_path / "trace.sqlite3"
    state = [100]
    clock = lambda: state[0]
    script = """
import asyncio, os, sys
from pathlib import Path
from naiyue_rag.core.trace_settings import TraceSettings
from naiyue_rag.storage.trace_store import TraceReader
from naiyue_rag.trace.writer import TraceWriter
async def main():
    path = Path(sys.argv[1])
    async with TraceWriter(path, TraceSettings(), clock=lambda:100) as writer:
        writer.start("stale", "persisted before crash", "")
        await asyncio.wrap_future(writer._executor.submit(lambda: None))
        assert TraceReader(path, clock=lambda:100).read_task("stale")["run_status"] == "running"
        os._exit(0)
asyncio.run(main())
"""
    subprocess.run([sys.executable, "-c", script, str(path)], check=True)
    reader = TraceReader(path, clock=clock)
    with pytest.raises(ValueError, match="trace_recovery_required"):
        reader.read_task("stale")
    assert reader.list_tasks()["items"] == []
    state[0] = 100 + 2 * DAY_US
    with TraceStore(path, clock=clock):
        with pytest.raises(TraceBusy):
            with TraceStore(path, clock=clock):
                pytest.fail("second writer opened the archive")
        task = reader.read_task("stale")
        assert task["run_status"] == "interrupted"
        assert task["expires_us"] == 100 + 7 * DAY_US
        destination = tmp_path / "export"
        with pytest.raises(ValueError, match="trace_partial_requires_diagnostic"):
            export_task(reader, "stale", destination)
        export = export_task(reader, "stale", destination, diagnostic=True)
        assert export["kind"] == "diagnostic"
        assert (destination / "manifest.json").is_file()


def test_missing_parent_is_partial_and_does_not_block_independent_events(tmp_path):
    import pytest
    from naiyue_rag.validation.trace_export import export_task

    path = tmp_path / "trace.sqlite3"

    async def record():
        async with TraceWriter(path, TraceSettings()) as writer:
            task = writer.start("task", "question", "")
            task.observe("missing_child", parent="unwritten")
            task.observe("independent_tool")
            assert await task.finish("cancelled") == "partial"
            assert task.observe("late") is None

    asyncio.run(record())
    reader = TraceReader(path)
    task = reader.read_task("task")
    assert [e["kind"] for e in task["events"]] == ["task_start", "independent_tool", "task_finish"]
    assert task["summary"]["missing"][0][0] == "missing_child"
    with pytest.raises(ValueError, match="trace_partial_requires_diagnostic"):
        export_task(reader, "task", tmp_path / "review")
    with TraceStore(path) as store:
        assert store.delete_task("task")["status"] == "deleted"
        assert store.delete_task("task")["status"] == "absent"


def test_shared_payload_survives_expiry_and_review_bundle_is_independent(tmp_path):
    from naiyue_rag.validation.trace_export import export_task

    path = tmp_path / "trace.sqlite3"
    clock = [10]

    async def record():
        async with TraceWriter(path, TraceSettings(), clock=lambda: clock[0]) as writer:
            a = writer.start("a", "same", "only A")
            assert await a.finish("completed", {"answer": "A"}) == "complete"
            clock[0] += DAY_US
            b = writer.start("b", "same", "only B")
            assert await b.finish("completed", {"answer": "B"}) == "complete"

    asyncio.run(record())
    reader = TraceReader(path, clock=lambda: clock[0])
    destination = tmp_path / "review"
    manifest = export_task(reader, "a", destination)
    clock[0] = 10 + 7 * DAY_US
    with TraceStore(path) as store:
        assert store.prune_expired(clock[0], 1) == {"tasks": 1, "payloads": 2}
        assert store.prune_expired(clock[0], 1) == {"tasks": 0, "payloads": 0}
    task = reader.read_task("b")
    question = next(ref for ref in task["events"][0]["refs"] if ref["role"] == "question")
    assert reader.read_payload("b", question) == b"same"
    assert (destination / manifest["payloads"][question["digest"]]["path"]).read_bytes() == b"same"


def test_commit_confirmation_retry_uses_same_event_key(tmp_path, monkeypatch):
    import sqlite3

    path = tmp_path / "trace.sqlite3"
    original = TraceStore.append
    calls = []

    def commit_then_interrupt(self, task_id, event, **options):
        seq = original(self, task_id, event, **options)
        if event[2] == "task_finish":
            calls.append(event[0])
            if len(calls) == 1:
                error = sqlite3.OperationalError("synthetic IO error after commit")
                error.sqlite_errorcode = sqlite3.SQLITE_IOERR
                raise error
        return seq

    monkeypatch.setattr(TraceStore, "append", commit_then_interrupt)

    async def record():
        async with TraceWriter(path, TraceSettings()) as writer:
            task = writer.start("t", "question", "")
            assert await task.finish("completed", {"answer": "A"}) == "complete"

    asyncio.run(record())
    assert calls == ["terminal", "terminal"]
    assert [e["kind"] for e in TraceReader(path).read_task("t")["events"]] == ["task_start", "task_finish"]


def test_bad_observation_data_is_reported_without_blocking_later_tasks(tmp_path):
    path = tmp_path / "trace.sqlite3"

    async def record():
        async with TraceWriter(path, TraceSettings()) as writer:
            bad = writer.start("bad", "question", "", scope=[object()])
            assert await bad.finish("failed") == "unavailable"
            okay = writer.start("okay", "question", "")
            assert await okay.finish("completed", {"answer": "success"}) == "complete"

    asyncio.run(record())
    assert [row["task_id"] for row in TraceReader(path).list_tasks()["items"]] == ["okay"]


def test_writer_groups_queued_events_and_preserves_order(tmp_path, monkeypatch):
    from threading import Event

    entered = Event()
    unblock = Event()
    append = TraceStore.append
    statements = []

    def gated(store, task_id, event, **kwargs):
        if task_id == "first" and event[2] == "task_start":
            store.db.set_trace_callback(statements.append)
            entered.set()
            assert unblock.wait(10)
        return append(store, task_id, event, **kwargs)

    monkeypatch.setattr(TraceStore, "append", gated)
    path = tmp_path / "trace.sqlite3"

    async def run():
        async with TraceWriter(path, TraceSettings()) as writer:
            first = writer.start("first", "one", "")
            try:
                assert await asyncio.to_thread(entered.wait, 10)
                next_task = writer.start("next", "two", "")
                parent = next_task.observe("tool_request")
                next_task.observe("tool_result", parent=parent)
                assert next_task.submit_finish("completed") == "pending"
                assert first.submit_finish("completed") == "pending"
            finally:
                unblock.set()

    asyncio.run(run())
    assert statements.count("COMMIT") == 2
    task = TraceReader(path).read_task("next")
    assert [e["kind"] for e in task["events"]] == ["task_start", "tool_request", "tool_result", "task_finish"]
    assert task["archive_status"] == "complete"


def test_stalled_writer_bounds_pending_terminals(tmp_path, monkeypatch):
    from threading import Event
    from naiyue_rag.trace import writer as trace_writer

    monkeypatch.setattr(trace_writer, "MAX_ACTIVE_RECORDINGS", 1)
    entered = Event()
    unblock = Event()
    append = TraceStore.append

    def gated(store, task_id, event, **kwargs):
        if task_id == "first" and event[2] == "task_finish":
            entered.set()
            assert unblock.wait(10)
        return append(store, task_id, event, **kwargs)

    monkeypatch.setattr(TraceStore, "append", gated)
    path = tmp_path / "trace.sqlite3"

    async def run():
        async with TraceWriter(path, TraceSettings()) as writer:
            first = writer.start("first", "one", "")
            assert first.submit_finish("completed") == "pending"
            try:
                assert await asyncio.to_thread(entered.wait, 10)
                for n in range(3):
                    rejected = writer.start(f"overload-{n}", "another", "")
                    assert rejected.submit_finish("completed") == "unavailable"
            finally:
                unblock.set()
            assert await first.finish("completed") == "complete"
            after = writer.start("after", "after", "")
            assert await after.finish("completed") == "complete"

    asyncio.run(run())
    assert {item["task_id"] for item in TraceReader(path).list_tasks()["items"]} == {"first", "after"}


def test_bad_event_in_batch_does_not_rollback_other_tasks(tmp_path, monkeypatch):
    from threading import Event

    entered = Event()
    unblock = Event()
    append = TraceStore.append

    def gated(store, task_id, event, **kwargs):
        if task_id == "first" and event[2] == "task_start":
            entered.set()
            assert unblock.wait(10)
        return append(store, task_id, event, **kwargs)

    monkeypatch.setattr(TraceStore, "append", gated)
    path = tmp_path / "trace.sqlite3"

    async def run():
        async with TraceWriter(path, TraceSettings()) as writer:
            first = writer.start("first", "one", "")
            try:
                assert await asyncio.to_thread(entered.wait, 10)
                first.observe("broken", parent="missing")
                first.submit_finish("completed")
                second = writer.start("second", "two", "")
                second.observe("independent")
                second.submit_finish("completed")
            finally:
                unblock.set()

    asyncio.run(run())
    reader = TraceReader(path)
    assert reader.read_task("first")["archive_status"] == "partial"
    second = reader.read_task("second")
    assert second["archive_status"] == "complete"
    assert [e["kind"] for e in second["events"]] == ["task_start", "independent", "task_finish"]


def test_terminal_body_limit_keeps_terminal_and_diagnoses_missing_result(tmp_path, monkeypatch):
    from naiyue_rag.trace import writer as trace_writer

    monkeypatch.setattr(trace_writer, "MAX_TERMINAL_BYTES", 1024)
    path = tmp_path / "trace.sqlite3"

    async def run():
        async with TraceWriter(path, TraceSettings()) as writer:
            task = writer.start("large", "question", "")
            assert task.submit_finish("completed", {"answer": "x" * 2048}) == "pending"
            assert await task.finish("completed") == "partial"

    asyncio.run(run())
    task = TraceReader(path).read_task("large")
    assert task["run_status"] == "completed"
    assert task["summary"]["missing"] == [["task_finish", "trace_terminal_body_limit"]]
    assert task["events"][-1]["refs"] == []


def test_queued_metadata_is_frozen(tmp_path):
    path = tmp_path / "trace.sqlite3"

    async def record():
        async with TraceWriter(path, TraceSettings()) as writer:
            source = ["initial"]
            task = writer.start("snapshot", "query", "", scope=source)
            source.append("changed")
            assert await task.finish("completed") == "complete"

    asyncio.run(record())
    root = TraceReader(path).read_task("snapshot")["events"][0]
    assert root["data"]["scope"] == ["initial"]


def test_terminal_disk_failure_is_repaired_in_live_writer(tmp_path, monkeypatch):
    import sqlite3

    path = tmp_path / "trace.sqlite3"
    original = TraceStore.append

    def append(store, task_id, event, **kwargs):
        if task_id == "fault" and event[2] == "task_finish":
            exc = sqlite3.OperationalError("synthetic disk full")
            exc.sqlite_errorcode = sqlite3.SQLITE_FULL
            raise exc
        return original(store, task_id, event, **kwargs)

    monkeypatch.setattr(TraceStore, "append", append)

    async def record():
        async with TraceWriter(path, TraceSettings(), clock=lambda: 100) as writer:
            reader = TraceReader(path, clock=lambda: 100)
            failed = writer.start("fault", "query", "")
            await asyncio.wrap_future(writer._idle)
            assert reader.read_task("fault")["run_status"] == "running"
            assert await failed.finish("completed") == "unavailable"
            good = writer.start("good", "query", "")
            assert await good.finish("completed") == "complete"
            row = reader.read_task("fault")
            assert row["run_status"] == "completed"
            assert row["archive_status"] == "partial"
            assert row["expires_us"] == 100 + 7 * DAY_US

    asyncio.run(record())


def test_locked_batch_retries_once_without_per_event_replay(tmp_path, monkeypatch):
    from contextlib import contextmanager
    import sqlite3

    from naiyue_rag.trace.writer import payload

    path = tmp_path / "trace.sqlite3"
    attempts = []
    rows = []

    @contextmanager
    def busy(_store):
        attempts.append("batch")
        error = sqlite3.OperationalError("synthetic busy")
        error.sqlite_errorcode = sqlite3.SQLITE_BUSY
        raise error
        yield

    original = TraceStore.append

    def append(store, task_id, event, **kwargs):
        rows.append(event[2])
        return original(store, task_id, event, **kwargs)

    async def record():
        async with TraceWriter(path, TraceSettings()) as writer:
            task = writer.start("batch", "query", "")
            await asyncio.wrap_future(writer._idle)
            with monkeypatch.context() as patch:
                patch.setattr(TraceStore, "batch", busy)
                patch.setattr(TraceStore, "append", append)
                def queue_batch():
                    for _ in range(8):
                        task.observe("step", payloads=(payload("note", "small"),))
                    return task.seal("completed")
                # Occupy the executor so every event is queued before the drain.
                terminal = await asyncio.wrap_future(writer._executor.submit(queue_batch))
                assert await asyncio.wrap_future(terminal) == "unavailable"
                assert attempts == ["batch", "batch"]
                assert rows == []

    asyncio.run(record())
    assert TraceReader(path).read_task("batch")["archive_status"] == "partial"


def test_repeated_cancellation_waits_until_archive_is_closed(tmp_path, monkeypatch):
    from threading import Event
    import pytest

    path = tmp_path / "trace.sqlite3"
    entered = Event()
    release = Event()
    original = TraceStore.append

    def gated(store, task_id, event, **kwargs):
        if event[2] == "task_start":
            entered.set()
            assert release.wait(10)
        return original(store, task_id, event, **kwargs)

    monkeypatch.setattr(TraceStore, "append", gated)

    async def run():
        writer = await TraceWriter(path, TraceSettings()).__aenter__()
        task = writer.start("shutdown", "question", "")
        assert await asyncio.to_thread(entered.wait, 10)
        terminal = task.seal("completed")
        waiting = asyncio.Event()
        wrap = asyncio.wrap_future

        def tracked(future, *args, **kwargs):
            if future is writer._idle:
                waiting.set()
            return wrap(future, *args, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(asyncio, "wrap_future", tracked)
            closer = asyncio.create_task(writer.__aexit__(None, None, None))
            try:
                await asyncio.wait_for(waiting.wait(), 5)
                closer.cancel()
                await asyncio.sleep(0)
                closer.cancel()
                await asyncio.sleep(0)
            finally:
                release.set()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(closer, 5)
        assert terminal.done() and terminal.result() == "complete"

    asyncio.run(run())
    with TraceStore(path):
        assert TraceReader(path).read_task("shutdown")["run_status"] == "completed"
