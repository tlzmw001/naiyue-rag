import multiprocessing
from pathlib import Path
import time
import threading

from naiyue_rag.serving.git_sync import GitSync


def _worker(directory, start, entered, release, receipts, executions):
    def run(job):
        executions.put(job.id)
        entered.set()
        assert release.wait(30)
        job.publishing(None, {}, {"outcome": "unchanged"})
        return {"outcome": "unchanged"}

    with GitSync(Path(directory), run, lambda: None, identity="test") as sync:
        assert start.wait(30)
        for _ in range(15):
            receipts.put(sync.request_sync())
        assert release.wait(30)


def test_two_processes_join_one_task(tmp_path):
    ctx = multiprocessing.get_context("spawn")
    start, entered, release = ctx.Event(), ctx.Event(), ctx.Event()
    receipts, executions = ctx.Queue(), ctx.Queue()
    children = [ctx.Process(target=_worker, args=(str(tmp_path), start, entered, release, receipts, executions))
                for _ in range(2)]
    for child in children:
        child.start()
    try:
        start.set()
        assert entered.wait(30)
        results = [receipts.get(timeout=30) for _ in range(30)]
        assert [row["disposition"] for row in results].count("started") == 1
        assert len({row["job_id"] for row in results}) == 1
        assert executions.get(timeout=5) == results[0]["job_id"]
    finally:
        release.set()
        for child in children:
            child.join(10)
            if child.is_alive():
                child.kill()
                child.join(5)
    assert [child.exitcode for child in children] == [0, 0]


def _finished(sync, job_id, *, timeout=10):
    until = time.monotonic() + timeout
    row = {}
    while time.monotonic() < until:
        row = sync.status(job_id)
        if row["state"] in {"succeeded", "failed", "interrupted"}:
            return row
        time.sleep(.01)
    raise AssertionError(
        f"sync did not finish after {timeout}s: job_id={job_id} state={row.get('state')} "
        f"stage={row.get('stage')} error_code={row.get('error_code')}"
    )


def test_wait_for_cold_sync_allows_progress_after_default_deadline(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import pytest

    clock = [0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(time, "sleep", lambda _: clock.__setitem__(0, clock[0] + 11))
    status = Mock(side_effect=[
        {"state": "running", "stage": "index", "error_code": None},
        {"state": "succeeded"},
    ])
    sync = SimpleNamespace(status=status)
    assert _finished(sync, "cold", timeout=60)["state"] == "succeeded"
    assert clock[0] == 11
    clock[0] = 0
    status.reset_mock(side_effect=True)
    status.return_value = {"state": "running", "stage": "index", "error_code": None}
    with pytest.raises(AssertionError, match="job_id=cold state=running stage=index error_code=None"):
        _finished(sync, "cold")


def test_schedule_default_and_shared_due(tmp_path):
    now = [100.]
    calls = []

    def run(job):
        calls.append(job.id)
        return {"outcome": "unchanged"}

    with GitSync(tmp_path, run, lambda: None, identity="test", clock=lambda: now[0]) as manual:
        assert manual.request_sync(scheduled=True) is None
    with GitSync(tmp_path, run, lambda: None, identity="test", interval_days=1, clock=lambda: now[0]) as first:
        with GitSync(tmp_path, run, lambda: None, identity="test", interval_days=1, clock=lambda: now[0]) as second:
            receipt = first.request_sync(scheduled=True)
            assert _finished(first, receipt["job_id"])["state"] == "succeeded"
            assert second.request_sync(scheduled=True) is None
            now[0] += 4 * 86400
            receipt = second.request_sync(scheduled=True)
            assert _finished(second, receipt["job_id"])["state"] == "succeeded"
            assert first.request_sync(scheduled=True) is None
    assert len(calls) == 2


def _crash_on_publication(directory, published):
    import json
    import os
    active_file = Path(directory) / "active.json"

    def run(job):
        identity = {"revision": 1, "version_id": "version", "bundle_id": "bundle"}
        job.publishing(None, identity, {"outcome": "published", "revision": 1, "bundle_id": "bundle"},
                       {"active": identity, "commit": "commit"})
        if published:
            active_file.write_text(json.dumps(identity))
        os._exit(19)

    with GitSync(Path(directory), run, lambda: None, identity="test") as sync:
        sync.request_sync()
        threading.Event().wait(30)


def test_process_death_reconciles_publication(tmp_path):
    import json
    from types import SimpleNamespace

    for published in (False, True):
        directory = tmp_path / str(published)
        ctx = multiprocessing.get_context("spawn")
        worker = ctx.Process(target=_crash_on_publication, args=(str(directory), published))
        worker.start()
        worker.join(20)
        if worker.is_alive():
            worker.kill()
            worker.join(5)
        assert worker.exitcode == 19

        def active():
            file = directory / "active.json"
            if file.exists():
                row = json.loads(file.read_text())
                return SimpleNamespace(revision=row["revision"], version=SimpleNamespace(**row))
            return None

        with GitSync(directory, lambda job: {"outcome": "unchanged"}, active, identity="test") as sync:
            with sync.store.transaction(write=False) as db:
                assert sync.store.job(db) is None
                state = db.execute("SELECT state FROM jobs").fetchone()[0]
                assert state == ("succeeded" if published else "interrupted")
                assert (sync.store.get(db, "baseline") is not None) == published
                marker = sync.store.get(db, "latest_success")
                if published:
                    assert marker == dict(job_id=db.execute("SELECT id FROM jobs").fetchone()[0],
                                          revision=1, bundle_id="bundle")
                else:
                    assert marker is None
            receipt = sync.request_sync()
            assert receipt["disposition"] == "started"
            assert _finished(sync, receipt["job_id"])["state"] == "succeeded"


def test_due_joins_manual_and_consumes_period(tmp_path):
    entered, release = threading.Event(), threading.Event()

    def run(job):
        entered.set()
        assert release.wait(20)
        return {"outcome": "unchanged"}

    with GitSync(tmp_path, run, lambda: None, identity="same", interval_days=1, clock=lambda: 100) as sync:
        first = sync.request_sync()
        try:
            assert entered.wait(5)
            joined = sync.request_sync(scheduled=True)
            assert joined["job_id"] == first["job_id"] and joined["disposition"] == "joined"
        finally:
            release.set()
        assert _finished(sync, first["job_id"])["state"] == "succeeded"
        assert sync.request_sync(scheduled=True) is None


def test_polling_survives_a_disappearing_sqlite_journal(tmp_path, monkeypatch):
    exists = Path.exists

    with GitSync(tmp_path, lambda job: {"outcome": "unchanged"}, lambda: None, identity="test") as sync:
        receipt = sync.request_sync()
        completed = _finished(sync, receipt["job_id"])
        assert completed["state"] == "succeeded"
        journal = sync.store.path.with_name(sync.store.path.name + "-journal")
        assert not journal.exists()

        def observed_before_commit(path, *args, **kwargs):
            return path == journal or exists(path, *args, **kwargs)

        monkeypatch.setattr(Path, "exists", observed_before_commit)
        assert sync.status(receipt["job_id"])["state"] == "succeeded"


def test_sync_receipt_survives_lost_terminal_commit_ack(tmp_path, monkeypatch):
    from contextlib import contextmanager
    from naiyue_rag.storage.git_sync_store import SyncError

    def run(job):
        result = {"outcome": "unchanged", "revision": 1}
        job.publishing(None, {"revision": 1}, result, {"commit": "test"})
        return result

    with GitSync(tmp_path, run, lambda: None, identity="test") as sync:
        transaction = sync.store.transaction
        lost = []

        @contextmanager
        def lose_ack(*, write=True):
            with transaction(write=write) as db:
                yield db
                committed = write and not lost and db.execute(
                    "SELECT 1 FROM jobs WHERE state = 'succeeded'"
                ).fetchone()
            if committed:
                lost.append(True)
                raise SyncError("sync_storage_failed")

        monkeypatch.setattr(sync.store, "transaction", lose_ack)
        receipt = sync.request_sync()
        sync._worker.join(10)
        result = sync.status(receipt["job_id"])
        assert lost == [True]
        assert (result["state"], result["outcome"], result["error_code"]) == ("succeeded", "unchanged", None)


def test_cancelled_git_host_startup_releases_registration(tmp_path, monkeypatch):
    import asyncio
    from types import SimpleNamespace
    import pytest
    from naiyue_rag.serving import git_sync_host as host

    entered, release, opened = (threading.Event() for _ in range(3))
    owners = []

    class HeldSync(GitSync):
        def __enter__(self):
            entered.set()
            assert release.wait(10)
            owners.append(self)
            try:
                return super().__enter__()
            finally:
                opened.set()

    monkeypatch.setattr(host, "GitSync", HeldSync)
    monkeypatch.setattr(host, "GitIngestion", lambda *_: SimpleNamespace(source="test", build="test"))
    cfg = SimpleNamespace(git_sync=SimpleNamespace(interval_days=0, keep_versions=3),
                          service=SimpleNamespace(shutdown_timeout_seconds=10))
    manager = SimpleNamespace(catalog=SimpleNamespace(path=tmp_path / "catalog", read=lambda: None))

    async def run():
        async def serve():
            async with host.open_git_sync(cfg, manager, None, None):
                raise AssertionError("cancelled startup entered host body")

        task = asyncio.create_task(serve())
        try:
            assert await asyncio.to_thread(entered.wait, 10)
            task.cancel()
            await asyncio.sleep(0)
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert await asyncio.to_thread(opened.wait, 10)
        try:
            with owners[0].store.transaction(write=False) as db:
                assert db.execute("SELECT count(*) FROM hosts").fetchone() == (0,)
        finally:
            if not owners[0]._stopping.is_set():
                owners[0].close()

    asyncio.run(run())


def test_close_returns_with_a_busy_worker_and_preserves_its_lease(tmp_path):
    entered, stopped, release = threading.Event(), threading.Event(), threading.Event()

    def run(job):
        entered.set()
        assert job.stop.wait(5)
        stopped.set()
        assert release.wait(5)
        return {"outcome": "unchanged"}

    with GitSync(tmp_path, run, lambda: None, identity="same", shutdown_timeout_seconds=0.05) as first:
        receipt = first.request_sync()
        try:
            assert entered.wait(5)
            first.close()
            assert stopped.is_set()
            with GitSync(tmp_path, run, lambda: None, identity="same") as second:
                joined = second.request_sync()
                assert joined["disposition"] == "joined"
                assert joined["job_id"] == receipt["job_id"]
                release.set()
                assert _finished(second, receipt["job_id"])["state"] == "succeeded"
        finally:
            release.set()


def test_committed_sync_wakes_both_hosts_and_retries_only_busy_pruning(tmp_path, monkeypatch):
    from queue import Queue
    from naiyue_rag.serving import git_maintenance
    from naiyue_rag.storage.git_sync_store import SyncError

    monkeypatch.setattr(git_maintenance, 'POLL_SECONDS', .1)
    monkeypatch.setattr(git_maintenance, 'RETRY_SECONDS', .1)
    probes = [Queue(), Queue()]
    pruned = Queue()
    prune_calls = []
    failed = threading.Event()

    def run(job):
        if failed.is_set():
            raise SyncError("sync_git_failed")
        return dict(outcome="unchanged", revision=7, bundle_id="bundle-7")

    def prune():
        prune_calls.append(1)
        if len(prune_calls) == 1:
            return 1
        pruned.put(True)
        return 0

    with GitSync(tmp_path, run, lambda: None, identity='same', interval_days=1) as first:
        with GitSync(tmp_path, run, lambda: None, identity='same', interval_days=1) as second:
            for index, host in enumerate((first, second)):
                host.start_maintenance(lambda receipt, stop, i=index: probes[i].put(receipt), prune, keep_versions=3)
            job_id = first.request_sync(scheduled=True)['job_id']
            expected = dict(job_id=job_id, revision=7, bundle_id="bundle-7")
            assert _finished(second, job_id)['outcome'] == 'unchanged'
            assert [q.get(timeout=5) for q in probes] == [expected, expected]
            assert pruned.get(timeout=5)
            failed.set()
            assert _finished(second, second.request_sync()['job_id'])['state'] == 'failed'
            with first.store.transaction(write=False) as db:
                assert first.store.get(db, "latest_success") == expected
    assert len(prune_calls) == 2
    assert all(q.empty() for q in probes)

    with GitSync(tmp_path, run, lambda: None, identity='same') as restarted:
        restarted.start_maintenance(lambda receipt, stop: probes[0].put(receipt), prune, keep_versions=3)
        assert probes[0].get(timeout=5) == expected


def test_blocking_post_sync_probe_does_not_hold_execution_lease_or_delay_prune(tmp_path):
    entered, pruned = threading.Event(), threading.Event()

    def probe(receipt, stop):
        entered.set()
        assert stop.wait(10)

    def prune():
        pruned.set()
        return 0

    def run(job):
        return dict(outcome="published", revision=1, bundle_id="one")

    with GitSync(tmp_path, run, lambda: None, identity='same') as service:
        service.start_maintenance(probe, prune, keep_versions=3)
        first = service.request_sync()
        assert entered.wait(5)
        assert pruned.wait(5)
        second = service.request_sync()
        assert second["job_id"] != first["job_id"]
        assert _finished(service, second["job_id"])["state"] == "succeeded"


def test_post_sync_probe_retries_temporary_contention(tmp_path, monkeypatch):
    from naiyue_rag.serving import git_maintenance
    from naiyue_rag.serving.control import RetrievalError

    monkeypatch.setattr(git_maintenance, 'POLL_SECONDS', .1)
    monkeypatch.setattr(git_maintenance, 'RETRY_SECONDS', .1)
    done = threading.Event()
    attempts = []

    def probe(marker, stop):
        attempts.append(marker)
        if len(attempts) == 1:
            raise RetrievalError('retrieval_overloaded')
        done.set()
        return 'warmed'

    def run(job):
        return dict(outcome="unchanged", revision=1, bundle_id="one")

    with GitSync(tmp_path, run, lambda: None, identity='same') as service:
        service.start_maintenance(probe, lambda: 0, keep_versions=3)
        receipt = service.request_sync()
        assert done.wait(3)
        assert [marker["job_id"] for marker in attempts] == [receipt["job_id"]] * 2


def _observe_in_another_host(directory, ready, stop, markers):
    from naiyue_rag.serving import git_maintenance

    git_maintenance.POLL_SECONDS = .1
    with GitSync(directory, lambda job: None, lambda: None, identity="shared") as host:
        host.start_maintenance(lambda marker, _: markers.put(marker), lambda: 0, keep_versions=3)
        ready.set()
        assert stop.wait(15)


def test_idle_process_observes_other_hosts_sync_without_a_request(tmp_path):
    ctx = multiprocessing.get_context("spawn")
    ready, stop, markers = ctx.Event(), ctx.Event(), ctx.Queue()
    observer = ctx.Process(target=_observe_in_another_host, args=(tmp_path, ready, stop, markers))
    observer.start()
    try:
        def publish(job):
            return dict(outcome="published", revision=9, bundle_id="nine")

        with GitSync(tmp_path, publish, lambda: None, identity="shared") as host:
            assert ready.wait(10)
            receipt = host.request_sync()
            assert markers.get(timeout=5) == dict(job_id=receipt["job_id"], revision=9, bundle_id="nine")
    finally:
        stop.set()
        observer.join(10)
        if observer.is_alive():
            observer.kill()
            observer.join(5)
    assert observer.exitcode == 0
