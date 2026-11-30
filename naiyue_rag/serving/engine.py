"""Slot-owned model clients, shared version leases and one independent writer."""
import threading
import time

from ..runtime import ApplicationRuntime
from ..core.errors import SettingsError
from .knowledge_access import DocumentRead, read_snapshot
from .resources import VersionResources
from .control import checkpoint, RetrievalError


class RetrievalEngine:
    def __init__(self, settings):
        self.settings = settings
        self._writer = ApplicationRuntime(settings)
        self._slots = []
        try:
            for _ in range(settings.retrieval.max_concurrent_queries):
                runtime = ApplicationRuntime(settings)
                self._slots.append(runtime)
                if runtime.registry.identity != self._writer.registry.identity:
                    raise SettingsError('invalid_models_settings')
        except Exception:
            for runtime in self._slots:
                runtime.close()
            self._writer.close()
            raise
        self._resources = VersionResources()
        self.check_online_ready = None
        self._condition = threading.Condition()
        self._writer_lock = threading.Lock()
        self._updating = False
        self._closing = False

    def read_active(self):
        return self._writer.manager.catalog.read()

    def prepare_index(self, active):
        return self._resources.lease(self._writer.manager, expected_active=active)

    def prepared_index_is_current(self, active):
        return self._resources.is_current(self._writer.manager, active)

    def prepare_slot(self, slot):
        runtime = self._slots[slot]
        with runtime._operation(blocking=True):
            checkpoint()
            runtime._query_pipeline()

    def execute(self, slot, control, query, **kwargs):
        checkpoint()
        runtime = self._slots[slot]
        pin_empty = getattr(control, "pin_empty", False)
        check_ready = self.check_online_ready if getattr(control, "online", False) else None
        with runtime._operation(blocking=pin_empty), self._resources.lease(
            runtime.manager, pin_empty=pin_empty, check_ready=check_ready
        ):
            checkpoint()
            if isinstance(query, DocumentRead):
                return read_snapshot(runtime.manager, self.settings, query)
            return runtime._query_pipeline().query(query, **kwargs)

    def close_slot(self, slot):
        runtime = self._slots[slot]
        if runtime is not None:
            self._close_runtime(runtime)

    def _close_runtime(self, runtime):
        if runtime._closed and (runtime._failed_closers or runtime._resources.clients):
            runtime._retry_close()
        else:
            runtime.close()

    def ingest(self, *, expected_revision, force=False):
        return self._update('ingest', expected_revision=expected_revision, force=force)

    def remove(self, document_id, *, expected_revision):
        return self._update('remove', document_id=document_id, expected_revision=expected_revision)

    def ingest_git(self, **options):
        return self._update('ingest_git', **options)

    def _update(self, operation, **kwargs):
        if not self._writer_lock.acquire(blocking=False):
            raise RetrievalError('retrieval_update_busy')
        try:
            with self._condition:
                if self._closing:
                    raise RetrievalError('retrieval_closed')
                self._updating = True
            try:
                return getattr(self._writer, operation)(**kwargs)
            finally:
                with self._condition:
                    self._updating = False
                    self._condition.notify_all()
        finally:
            self._writer_lock.release()

    def documents(self, *, expected_revision=None):
        with self._condition:
            if self._closing:
                raise RetrievalError('retrieval_closed')
        return self._writer.manager.list_documents(expected_revision=expected_revision).to_dict()

    def document(self, document_id, *, expected_revision=None):
        with self._condition:
            if self._closing:
                raise RetrievalError('retrieval_closed')
        return self._writer.manager.get_document_detail(document_id, expected_revision=expected_revision).to_dict()

    def close(self, *, deadline=None):
        if deadline is None:
            deadline = time.monotonic() + self.settings.retrieval.shutdown_timeout_seconds
        with self._condition:
            self._closing = True
            while self._updating:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RetrievalError('retrieval_shutdown_timeout')
                self._condition.wait(remaining)
        try:
            self._resources.close()
        finally:
            self._close_runtime(self._writer)

    def stop_admission(self):
        with self._condition:
            self._closing = True
