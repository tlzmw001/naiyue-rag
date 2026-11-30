"""One long-lived retrieval service for Python, future Agent and MCP adapters."""
from contextvars import Context
from ..core.application_settings import ApplicationSettings, _assemble
from ..core.errors import SettingsError, StorageError
from ..query.query_processor import QueryProcessor
from pathlib import Path
import asyncio
import math
import hashlib
import json
import logging
import os
import platform
import time
import threading
from .engine import RetrievalEngine
from .scheduler import Scheduler
from .control import RetrievalError
from .warmup import StartupWarmup, online_request, pin_empty, warmup_error

LOGGER = logging.getLogger(__name__)


class RetrievalService:
    def __init__(self, settings):
        if type(settings) is not ApplicationSettings:
            raise SettingsError('invalid_application_settings')
        self.settings = _assemble(Path(settings.config_path), settings.to_dict())
        self._engine = RetrievalEngine(self.settings)
        self._close_lock = threading.Lock()
        self._warmup = None
        self._deferred_close = False
        self._processor = QueryProcessor(self._engine._writer.registry.encoding_settings(),
                                        max_scope_documents=self.settings.storage.max_documents)
        self._scheduler = Scheduler(self._engine.execute, self.settings.retrieval,
                                    on_worker_exit=self._engine.close_slot)

    def start_warmup(self, role):
        if self._warmup is not None or not self.settings.warmup.enabled:
            return
        if role not in ("http", "mcp"):
            raise ValueError("invalid_warmup_role")
        settings = self.settings
        raw = (platform.node(), platform.machine(), os.cpu_count(), settings.storage.storage_root,
               settings.chroma.to_dict(), settings.bm25.to_dict(), self.registry.identity,
               settings.encoding.model, settings.rerank.backend, settings.rerank.model,
               settings.retrieval.max_concurrent_queries)
        fingerprint = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
        self._warmup = StartupWarmup(settings.warmup, settings.data_root, role, fingerprint,
                                     settings.retrieval.max_concurrent_queries)
        self._engine.check_online_ready = self._check_execution_version
        self._warmup.start(self._engine)

    def warmup_status(self):
        if self._warmup is not None:
            return self._warmup.snapshot()
        return dict(state="disabled", slots_ready=0, slots_total=self.settings.retrieval.max_concurrent_queries,
                    stage=None, prepared_revision=None, elapsed_seconds=None, estimate_source=None,
                    estimated_remaining_seconds=None, retry_after_seconds=None, cause_code=None)

    async def require_ready(self):
        state = self.warmup_status()
        git_ready = self.settings.git_sync is not None and state["state"] == "ready"
        if state["state"] in ("empty", "failed") or git_ready:
            try:
                async with asyncio.timeout(self.settings.retrieval.request_timeout_seconds):
                    await asyncio.to_thread(self._check_new_version, check_ready=git_ready)
            except TimeoutError:
                raise RetrievalError("retrieval_timeout") from None
            state = self.warmup_status()
        if state["state"] in ("warming", "failed"):
            detail = warmup_error(state)
            raise RetrievalError(detail["code"], detail=detail)
        if state["state"] == "stopping":
            raise RetrievalError("retrieval_closed")
        return state["state"] == "empty"

    def _check_execution_version(self, active):
        warmup = self._warmup
        warmup.start(self._engine, active=active, after_sync=True)
        state = warmup.snapshot()
        if state["state"] in ("warming", "failed"):
            detail = warmup_error(state)
            raise RetrievalError(detail["code"], detail=detail)
        if state["state"] == "stopping":
            raise RetrievalError("retrieval_closed")

    def _check_new_version(self, *, published=False, check_ready=False):
        warmup = self._warmup
        if warmup is None:
            return
        with warmup.lock:
            if published:
                warmup.publication_generation += 1
            state = warmup.state
        if state in ("empty", "failed") or (check_ready and state == "ready"):
            try:
                active = self._engine.read_active()
            except StorageError as error:
                if not published:
                    raise
                LOGGER.warning("retrieval_warmup_version_check_failed code=%s", error.code)
                return
            # A different Git host can publish before its notification reaches
            # this host. Prepare that index off the request's scheduler slot.
            warmup.start(self._engine, observed_state=state, active=active,
                         after_sync=check_ready and state == "ready")

    def _ingest_git(self, **options):
        result = self._engine.ingest_git(**options)
        self._check_new_version(published=True)
        return result

    def _warm_after_sync(self, receipt, stop):
        warmup = self._warmup
        if warmup is None:
            return "skipped_disabled"
        if stop.is_set() or warmup.stop.is_set():
            raise RetrievalError("retrieval_cancelled")
        active = self._engine.read_active()
        if active is None or (active.revision, active.version.bundle_id) != (
            receipt["revision"], receipt["bundle_id"]
        ):
            return "superseded"
        worker = warmup.start(self._engine, active=active, after_sync=True)
        # Native preparation can outlast a query deadline. Its existing owner
        # handles shutdown; stopping this sync watcher must never join it indefinitely.
        while worker is not None and worker.is_alive():
            if stop.is_set() or warmup.stop.is_set():
                raise RetrievalError("retrieval_cancelled")
            worker.join(0.25)
        if stop.is_set() or warmup.stop.is_set():
            raise RetrievalError("retrieval_cancelled")
        state = warmup.snapshot()
        if state["state"] == "failed":
            raise RetrievalError("retrieval_warmup_failed", detail=warmup_error(state))
        if state["prepared_revision"] != active.revision:
            return "superseded"
        if not active.version.chunk_count:
            return "skipped_empty"

        # Reserve a normal scheduler-owned slot. A fresh context isolates the
        # maintenance call from task-local Agent observers and empty-snapshot pins.
        handle = Context().run(self.submit, self.settings.git_sync.warmup_query,
                               expected_revision=active.revision)
        while True:
            if stop.is_set() or warmup.stop.is_set():
                handle.cancel()
                raise RetrievalError("retrieval_cancelled")
            if handle.wait_backend(0.25) or time.monotonic() >= handle.control.deadline:
                break
        try:
            handle.result()
        except ValueError as error:
            if getattr(error, "code", None) == "catalog_revision_conflict":
                return "superseded"
            raise
        return "warmed"

    @property
    def registry(self):
        return self._engine._writer.registry

    def submit(self, query, *, scope_document_ids=None, exclude_document_ids=None,
               expected_revision=None, timeout_seconds=None):
        received = time.monotonic()
        seconds = self.settings.retrieval.request_timeout_seconds if timeout_seconds is None else timeout_seconds
        if type(seconds) not in (int,float) or not math.isfinite(seconds) or seconds<=0:
            raise RetrievalError('retrieval_invalid_request')
        processed = self._processor.process(query, scope_document_ids=scope_document_ids,
            exclude_document_ids=exclude_document_ids, expected_revision=expected_revision)
        return self._submit_processed(processed, received + seconds)

    async def _submit_online(self, **query):
        deadline = time.monotonic() + self.settings.retrieval.request_timeout_seconds
        processed = self._processor.process(**query)
        empty = await self.require_ready()
        token = pin_empty.set(empty)
        online = online_request.set(True)
        try:
            return self._submit_processed(processed, deadline)
        finally:
            online_request.reset(online)
            pin_empty.reset(token)

    def _submit_processed(self, processed, deadline):
        scope=None if processed.scope_document_ids is None else list(processed.scope_document_ids)
        remaining=deadline-time.monotonic()
        if remaining<=0:raise RetrievalError('retrieval_timeout')
        return self._scheduler.submit(processed.raw_query, scope_document_ids=scope,
            exclude_document_ids=list(processed.exclude_document_ids), expected_revision=processed.expected_revision,
            timeout_seconds=remaining)

    def query(self, query, *, scope_document_ids=None, exclude_document_ids=None,
              expected_revision=None, timeout_seconds=None):
        return self.submit(query, scope_document_ids=scope_document_ids, exclude_document_ids=exclude_document_ids,
                           expected_revision=expected_revision, timeout_seconds=timeout_seconds).result()

    def ingest(self, *, expected_revision, force=False):
        result = self._engine.ingest(expected_revision=expected_revision, force=force)
        self._check_new_version(published=True)
        return result

    def open_git_sync(self):
        from .git_sync_host import open_git_sync
        return open_git_sync(self.settings, self._engine._writer.manager, self.registry, self._ingest_git,
                             after_sync=self._warm_after_sync)

    def documents(self, *, expected_revision=None):
        return self._engine.documents(expected_revision=expected_revision)

    def document(self, document_id, *, expected_revision=None):
        return self._engine.document(document_id, expected_revision=expected_revision)

    def remove(self, document_id, *, expected_revision):
        result = self._engine.remove(document_id, expected_revision=expected_revision)
        self._check_new_version(published=True)
        return result

    def status(self):
        return self._scheduler.status()

    def close(self):
        with self._close_lock:
            self._close()

    def _close(self):
        if self._deferred_close:
            return
        deadline = time.monotonic() + self.settings.retrieval.shutdown_timeout_seconds
        worker = self._warmup.stop_admission() if self._warmup is not None else None
        self._engine.stop_admission()
        if worker is not None:
            worker.join(max(0, deadline - time.monotonic()))
            if worker.is_alive():
                self._deferred_close = True

                def finish():
                    worker.join()
                    try:
                        self._finish_close()
                    except Exception:
                        LOGGER.error("retrieval_warmup_cleanup_failed")

                threading.Thread(target=finish, name="nyr-warmup-cleanup", daemon=True).start()
                LOGGER.error("retrieval_warmup_shutdown_timeout")
                raise RetrievalError("retrieval_shutdown_timeout")
        self._finish_close(deadline)

    def _finish_close(self, deadline=None):
        try:
            self._scheduler.close(deadline=deadline)
        finally:
            if self._scheduler.status()['executing'] == 0:
                self._engine.close(deadline=deadline)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            self.close()
        except Exception:
            if exc_type is None:
                raise
            import logging
            logging.getLogger(__name__).error('retrieval_cleanup_failed code=retrieval_cleanup_failed')
