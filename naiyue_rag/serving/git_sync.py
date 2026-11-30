"""Shared admission, scheduling and recovery for one Git-managed knowledge base."""
from concurrent.futures import Future, wait
from contextlib import ExitStack
import logging
from pathlib import PurePosixPath
import re
import threading
import time
from uuid import uuid4

from ..storage.git_sync_store import ACTIVE, SyncError, SyncStore
from ..storage.trace_lock import TraceBusy, writer_lock
from .git_maintenance import GitMaintenance

LOGGER = logging.getLogger(__name__)
DAY_SECONDS = 86400


def active_identity(active):
    if active is None:
        return None
    return {"revision": active.revision, "version_id": active.version.version_id,
            "bundle_id": active.version.bundle_id}


class SyncJob:
    def __init__(self, owner, job_id):
        self.owner = owner
        self.id = job_id
        self.stop = owner._stopping

    def update(self, **updates):
        with self.owner.store.transaction() as db:
            row = self.owner.store.job(db, self.id)
            self.owner.store.save_job(db, row | updates)

    def baseline(self):
        with self.owner.store.transaction(write=False) as db:
            return self.owner.store.get(db, "baseline")

    def publishing(self, base, target, result, baseline=None):
        self.update(state="publishing", stage="activate", intent={
            "base": base, "target": target, "result": result, "baseline": baseline,
        })


class GitSync:
    def __init__(self, directory, run, active, *, identity, interval_days=0, clock=time.time,
                 shutdown_timeout_seconds=10):
        self.store = SyncStore(directory)
        self.run = run
        self.active = active
        self.identity = identity
        self.interval_days = interval_days
        self.clock = clock
        self.shutdown_timeout_seconds = shutdown_timeout_seconds
        self._mutex = threading.Lock()
        self._close_lock = threading.Lock()
        self._closed = None
        self._stopping = threading.Event()
        self._worker = None
        self._timer = None
        self._maintenance = None
        self._host = uuid4().hex
        self._host_lock = ExitStack()

    def _host_path(self, name):
        if re.fullmatch(r"[0-9a-f]{32}", name) is None:
            raise SyncError("sync_storage_invalid")
        return self.store.directory / f"git-sync-host-{name}.lock"

    def __enter__(self):
        try:
            with self.store.transaction() as db:
                for name, identity in db.execute("SELECT id,identity FROM hosts").fetchall():
                    try:
                        with writer_lock(self._host_path(name)):
                            db.execute("DELETE FROM hosts WHERE id=?", (name,))
                        self._host_path(name).unlink(missing_ok=True)
                    except TraceBusy:
                        if identity != self.identity:
                            raise SyncError("sync_configuration_conflict") from None
                self._host_lock.enter_context(writer_lock(self._host_path(self._host)))
                db.execute("INSERT INTO hosts VALUES(?,?)", (self._host, self.identity))
                schedule = self.store.get(db, "schedule") or {}
                if schedule.get("days") != self.interval_days:
                    last = schedule.get("last_scheduled_at") if schedule.get("days") else None
                    due = self.clock() if last is None else last + self.interval_days * DAY_SECONDS
                    self.store.put(db, "schedule", {"days": self.interval_days,
                                   "next_due_at": due if self.interval_days else None,
                                   "last_scheduled_at": last})
            self._admit(recover_only=True)
        except BaseException:
            self._host_lock.close()
            raise
        return self

    def start_timer(self):
        if self.interval_days and self._timer is None:
            timer = threading.Thread(target=self._tick, name="git-sync-timer", daemon=True)
            timer.start()
            self._timer = timer

    def start_maintenance(self, after_sync, prune, *, keep_versions):
        if self._maintenance is None:
            self._maintenance = GitMaintenance(self.store, self._stopping, after_sync, prune, keep_versions)
            self._maintenance.start()

    def _tick(self):
        while not self._stopping.is_set():
            try:
                self.request_sync(scheduled=True)
                with self.store.transaction(write=False) as db:
                    due = self.store.get(db, "schedule")["next_due_at"]
                delay = min(60, max(0.1, due - self.clock()))
            except (OSError, SyncError) as exc:
                LOGGER.warning("git_sync_schedule_failed code=%s", getattr(exc, "code", "sync_storage_failed"))
                delay = 5
            self._stopping.wait(delay)

    def close(self):
        self._stopping.set()
        if self._maintenance is not None:
            self._maintenance.wake()
        with self._close_lock:
            if self._closed is None:
                self._closed = Future()
                threading.Thread(target=self._finish_close, name="git-sync-close", daemon=True).start()
        if wait((self._closed,), timeout=self.shutdown_timeout_seconds).done:
            self._closed.result()
        else:
            LOGGER.warning("git_sync_shutdown_timeout host_id=%s", self._host)

    def _finish_close(self):
        try:
            self._drain()
        except Exception as exc:
            LOGGER.error("git_sync_close_failed error_type=%s", type(exc).__name__)
            self._closed.set_exception(exc)
        else:
            self._closed.set_result(None)

    def _drain(self):
        if self._timer is not None:
            self._timer.join()
        with self._mutex:
            worker = self._worker
        if worker is not None:
            worker.join()
        if self._maintenance is not None:
            self._maintenance.join()
        try:
            with self.store.transaction() as db:
                db.execute("DELETE FROM hosts WHERE id=?", (self._host,))
        finally:
            self._host_lock.close()
            self._host_path(self._host).unlink(missing_ok=True)

    def __exit__(self, *exc_info):
        self.close()

    def repository_paths(self, revision, bundle_id, paths):
        with self.store.transaction(write=False, timeout=0) as db:
            baseline = self.store.get(db, "baseline")
        if not baseline or "source_directory" not in baseline:
            return {}
        indexed = baseline["active"]
        if indexed["revision"] != revision or indexed["bundle_id"] != bundle_id:
            return {}
        prefix = PurePosixPath(baseline["source_directory"])
        return {path: (prefix / path).as_posix() for path in paths if path in baseline["manifest"]}

    def status(self, job_id):
        with self.store.transaction(write=False) as db:
            row = self.store.job(db, job_id)
        if row is None:
            raise SyncError("sync_job_not_found")
        return self._receipt(row, "status")

    @staticmethod
    def _receipt(row, disposition):
        fields = ("job_id", "state", "stage", "target_commit", "outcome", "revision",
                  "bundle_id", "added", "updated", "removed", "encoded", "error_code",
                  "fetch_seconds", "encode_seconds", "vector_seconds", "bm25_seconds")
        return {"disposition": disposition, **{key: row.get(key) for key in fields}}

    def request_sync(self, *, scheduled=False):
        with self._mutex:
            if self._stopping.is_set():
                raise SyncError("sync_service_closed")
            return self._admit(scheduled=scheduled)

    def _consume_due(self, db, schedule, now):
        interval = self.interval_days * DAY_SECONDS
        due = schedule["next_due_at"]
        self.store.put(db, "schedule", schedule | {"last_scheduled_at": now,
                       "next_due_at": due + (int((now - due) // interval) + 1) * interval})

    def _admit(self, *, scheduled=False, recover_only=False):
        for attempt in range(5):
            row = None
            with ExitStack() as lock:
                try:
                    with self.store.transaction() as db:
                        now = self.clock()
                        if scheduled:
                            schedule = self.store.get(db, "schedule")
                            if not self.interval_days or schedule["next_due_at"] > now:
                                return None
                        active = self.store.job(db)
                        if recover_only and active is None:
                            return None
                        try:
                            lock.enter_context(writer_lock(self.store.lock))
                        except TraceBusy:
                            if active is not None:
                                if scheduled:
                                    self._consume_due(db, schedule, now)
                                return self._receipt(active, "joined")
                        else:
                            if active is None:
                                row = {"job_id": str(uuid4()), "state": "accepted", "stage": "fetch",
                                       "trigger": "scheduled" if scheduled else "manual", "created_at": now}
                                self.store.save_job(db, row)
                                if scheduled:
                                    self._consume_due(db, schedule, now)
                except SyncError:
                    # COMMIT can fail after the row became durable. Recheck while
                    # still holding the execution lease before dispatching it.
                    if row is None:
                        raise
                    with self.store.transaction(write=False) as db:
                        persisted = self.store.job(db, row["job_id"])
                    if persisted != row:
                        raise
                if row is not None:
                    lease = lock.pop_all()
                    worker = threading.Thread(target=self._execute, args=(row["job_id"], lease),
                                              name="git-sync-worker", daemon=True)
                    try:
                        worker.start()
                    except RuntimeError:
                        with lease:
                            self._finish(row["job_id"], "failed", error_code="sync_dispatch_failed")
                        raise SyncError("sync_dispatch_failed") from None
                    self._worker = worker
                    return self._receipt(row, "started")
                if active is not None:
                    if not self._reconcile(active):
                        if recover_only:
                            return None
                        raise SyncError("sync_reconciliation_pending")
                    if recover_only:
                        return None
            if attempt < 4:
                time.sleep(0.01)
        raise SyncError("sync_admission_busy")

    def _finish(self, job_id, state, *, baseline=None, **details):
        published = state == "succeeded" and details.get("revision") is not None and details.get("bundle_id") is not None
        with self.store.transaction() as db:
            row = self.store.job(db, job_id)
            row.pop("intent", None)
            self.store.save_job(db, row | details | {"state": state, "finished_at": self.clock()})
            if baseline is not None:
                self.store.put(db, "baseline", baseline)
            if published:
                self.store.put(db, "latest_success", dict(job_id=job_id, revision=details["revision"],
                                                          bundle_id=details["bundle_id"]))
        if published and self._maintenance is not None:
            self._maintenance.wake()

    def _reconcile(self, row, error_code=None):
        if row["state"] not in ACTIVE:
            return True
        uid = row["job_id"]
        intent = row.get("intent")
        if intent is None:
            self._finish(uid, "failed" if error_code else "interrupted",
                         error_code=error_code or "sync_interrupted")
            return True
        try:
            current = active_identity(self.active())
        except (ValueError, OSError, SyncError):
            SyncJob(self, uid).update(stage="reconcile", error_code="sync_reconciliation_pending")
            return False
        if current == intent["target"]:
            self._finish(uid, "succeeded", baseline=intent["baseline"], error_code=None, **intent["result"])
        elif current == intent["base"]:
            self._finish(uid, "failed" if error_code else "interrupted",
                         error_code=error_code or "sync_interrupted")
        else:
            self._finish(uid, "failed", error_code="sync_revision_conflict")
        return True

    def _execute(self, job_id, lease):
        with lease:
            job = SyncJob(self, job_id)
            try:
                job.update(state="running")
                result = self.run(job)
                with self.store.transaction(write=False) as db:
                    intent = self.store.job(db, job_id).get("intent")
                self._finish(job_id, "succeeded", baseline=intent["baseline"] if intent else None, **result)
            except Exception as exc:
                code = getattr(exc, "code", "sync_execution_failed")
                LOGGER.warning("git_sync_failed job_id=%s code=%s", job_id, code)
                try:
                    with self.store.transaction(write=False) as db:
                        row = self.store.job(db, job_id)
                    self._reconcile(row, code)
                except (OSError, SyncError):
                    LOGGER.error("git_sync_result_record_failed job_id=%s", job_id)
