"""Observe committed syncs across hosts; prepare each host and prune the shared catalog."""
import logging
import threading
import time

from ..core.errors import QueryJobError, StorageError
from ..storage.git_sync_store import SyncError
from ..storage.trace_lock import TraceBusy, writer_lock
from .control import RetrievalError

LOGGER = logging.getLogger("uvicorn.error.naiyue_git_maintenance")
LOGGER.setLevel(logging.INFO)
POLL_SECONDS = 5
RETRY_SECONDS = 30


class GitMaintenance:
    def __init__(self, store, stop, after_sync, prune, keep_versions):
        self.store = store
        self.stop = stop
        self.after_sync = after_sync
        self.prune = prune
        self.keep_versions = keep_versions
        self.workers = []

    def start(self):
        for name, action in (("probe", self._probe), ("prune", self._prune)):
            if name == "probe" and self.after_sync is None:
                continue
            wake = threading.Event()
            thread = threading.Thread(target=self._observe, args=(name, action, wake),
                                      name=f"git-sync-{name}", daemon=True)
            thread.start()
            self.workers.append((thread, wake))

    def wake(self):
        for _, wake in self.workers:
            wake.set()

    def join(self):
        for thread, _ in self.workers:
            thread.join()

    def _observe(self, name, action, wake):
        completed = None
        attempted = None
        retry_at = 0.0
        while not self.stop.is_set():
            wake.clear()
            if self.stop.is_set():
                return
            try:
                with self.store.transaction(write=False) as db:
                    marker = self.store.get(db, "latest_success")
                if marker is not None and marker != completed and (marker != attempted or time.monotonic() >= retry_at):
                    attempted = marker
                    if action(marker):
                        completed = marker
                    else:
                        retry_at = time.monotonic() + RETRY_SECONDS
            except (SyncError, OSError, ValueError) as error:
                LOGGER.warning("git_sync_maintenance_failed action=%s error_type=%s", name, type(error).__name__)
            wake.wait(POLL_SECONDS)

    def _probe(self, marker):
        try:
            outcome = self.after_sync(marker, self.stop)
        except Exception as error:
            code = error.code if isinstance(error, (RetrievalError, QueryJobError, StorageError)) else type(error).__name__
            LOGGER.warning("git_sync_probe_failed job_id=%s revision=%s code=%s",
                           marker["job_id"], marker["revision"], code)
            if code in {"retrieval_overloaded", "catalog_busy"}:
                return False
        else:
            if outcome not in ("warmed", "skipped_disabled", "skipped_empty", "superseded"):
                outcome = "completed"
            LOGGER.info("git_sync_probe_finished job_id=%s revision=%s outcome=%s",
                        marker["job_id"], marker["revision"], outcome)
        # Model failures are retried on the next completed sync or host restart.
        return True

    def _prune(self, marker):
        target = dict(job_id=marker["job_id"], keep_versions=self.keep_versions)
        try:
            with writer_lock(self.store.directory / "git-sync-prune.lock"):
                with self.store.transaction(write=False) as db:
                    if (self.store.get(db, "latest_success") != marker
                            or self.store.get(db, "prune_completed") == target):
                        return True
                if self.stop.is_set():
                    return False
                deferred = self.prune()
                if deferred:
                    LOGGER.info("git_sync_prune_deferred job_id=%s revision=%s count=%s",
                                marker["job_id"], marker["revision"], deferred)
                    return False
                with self.store.transaction() as db:
                    self.store.put(db, "prune_completed", target)
        except TraceBusy:
            return False
        except Exception as error:
            code = error.code if isinstance(error, (StorageError, SyncError)) else type(error).__name__
            LOGGER.warning("git_sync_prune_failed job_id=%s revision=%s code=%s",
                           marker["job_id"], marker["revision"], code)
            return False
        LOGGER.info("git_sync_pruned job_id=%s revision=%s keep_versions=%s",
                    marker["job_id"], marker["revision"], self.keep_versions)
        return True
