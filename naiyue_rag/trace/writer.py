"""A single bounded writer shared by independent Agent tasks."""

import asyncio
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
import json
import logging
import sqlite3
from threading import Lock
import uuid

from ..storage.trace_store import TraceStore, json_text, now_us

LOGGER = logging.getLogger(__name__)
MAX_PENDING_EVENTS = 4096
MAX_PENDING_BYTES = 64 * 1024 * 1024
MAX_ACTIVE_RECORDINGS = 128
MAX_TERMINAL_BYTES = 512 * 1024
MAX_BATCH_EVENTS = 32
MAX_BATCH_BYTES = 1024 * 1024
COMMIT_CONFIRMATION_SECONDS = 2


def payload(role, value, ordinal=1, *, text=False):
    # Plain text is immutable. Encode it on the writer, after admission.
    return (role, ordinal, "text" if text else "json",
            value if text else json_text(value).encode("utf-8"))


class TraceWriter:
    def __init__(self, path, settings, *, clock=now_us):
        self.settings = settings
        self.clock = clock
        self.store = TraceStore(path, clock=clock)
        self._lock = Lock()
        self._count = self._bytes = self._active = 0
        self._pending = deque()
        self._terminal_repairs = {}
        self._closing = False
        self._idle = Future()
        self._idle.set_result(None)

    async def __aenter__(self):
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="trace-writer")
        opened = asyncio.wrap_future(self._executor.submit(self.store.__enter__))
        try:
            await asyncio.shield(opened)
        except BaseException:
            try:
                await opened
            except (OSError, ValueError, sqlite3.Error):
                # The store's ExitStack already closed every acquired resource.
                pass
            else:
                await asyncio.wrap_future(self._executor.submit(self.store.__exit__, None, None, None))
            finally:
                await asyncio.to_thread(self._executor.shutdown)
            raise
        self._cleanup = asyncio.create_task(self._clean())
        self._repair_timer = asyncio.create_task(self._recover_terminals())
        return self

    async def _clean(self):
        while True:
            try:
                while True:
                    count = self.settings.cleanup_batch_size
                    result = await asyncio.wrap_future(self._executor.submit(
                        self.store.prune_expired, self.clock(), count))
                    if result["tasks"] < count:
                        break
                    await asyncio.sleep(0)
            except Exception as exc:
                LOGGER.error("trace_cleanup_failed error_type=%s", type(exc).__name__)
            await asyncio.sleep(self.settings.cleanup_interval_seconds)

    async def _recover_terminals(self):
        while True:
            await asyncio.sleep(1)
            await asyncio.wrap_future(self._executor.submit(self._repair_terminals))

    async def __aexit__(self, *exc):
        with self._lock:
            self._closing = True
            idle = self._idle
        closing = asyncio.create_task(self._close(idle, exc))
        cancellation = None
        while not closing.done():
            try:
                await asyncio.shield(closing)
            except asyncio.CancelledError as exc:
                cancellation = exc
        closing.result()
        if cancellation is not None:
            raise cancellation

    async def _close(self, idle, exc):
        self._cleanup.cancel()
        self._repair_timer.cancel()
        await asyncio.gather(self._cleanup, self._repair_timer, return_exceptions=True)
        try:
            await asyncio.wrap_future(idle)
            await asyncio.wrap_future(self._executor.submit(self._repair_terminals))
        finally:
            try:
                await asyncio.wrap_future(self._executor.submit(self.store.__exit__, *exc))
            finally:
                await asyncio.to_thread(self._executor.shutdown)

    def enqueue(self, task, event, *, admission=None, terminal=None):
        snapshot = json_text(event[5:7]).encode()
        event = (*event[:5], snapshot, (), tuple(event[7]))
        size = len(snapshot) + 512
        if terminal is not None:
            status, summary = terminal
            try:
                summary = json.loads(json_text(summary))
            except (ValueError, TypeError, RecursionError) as exc:
                summary = {"schema_version": 1}
                task.missing.append((event[2], type(exc).__name__))
                LOGGER.warning("trace_invalid_terminal_summary task_id=%s", task.id)
            terminal = (status, summary)
        for _, _, _, body in event[7]:
            size += len(body) * (4 if isinstance(body, str) and not body.isascii() else 1)
        with self._lock:
            if self._closing:
                reason = "trace_writer_closed"
            elif admission is not None and self._active >= MAX_ACTIVE_RECORDINGS:
                reason = "trace_recordings_full"
            elif terminal is None and (self._count >= MAX_PENDING_EVENTS
                                       or self._bytes + size > MAX_PENDING_BYTES):
                reason = "trace_queue_full"
            else:
                reason = None
            if reason:
                task.missing.append((event[2], reason))
                LOGGER.warning("%s task_id=%s event=%s", reason, task.id, event[2])
                return None
            if admission is not None:
                self._active += 1
            if terminal is not None and size > MAX_TERMINAL_BYTES:
                task.missing.append((event[2], "trace_terminal_body_limit"))
                event = event[:-1] + ((),)
                size = 512
                LOGGER.warning("trace_terminal_body_limit task_id=%s", task.id)
            future = Future()
            self._pending.append((task, event, size, admission, terminal, future))
            self._count += 1
            self._bytes += size
            if self._idle.done():
                self._idle = Future()
                self._executor.submit(self._drain_batch)
            return future

    def _drain_batch(self):
        batch = []
        size = 0
        with self._lock:
            while self._pending and len(batch) < MAX_BATCH_EVENTS:
                if batch and size + self._pending[0][2] > MAX_BATCH_BYTES:
                    break
                item = self._pending.popleft()
                batch.append(item)
                size += item[2]
        results = self._write_batch(batch)
        if any(result not in ("partial", "unavailable") for result in results):
            self._repair_terminals()
        with self._lock:
            self._count -= len(batch)
            self._bytes -= size
            self._active -= sum(item[4] is not None and result != "unavailable"
                                for item, result in zip(batch, results, strict=True))
            if self._pending:
                self._executor.submit(self._drain_batch)
            else:
                self._idle.set_result(None)
        for item, result in zip(batch, results, strict=True):
            item[-1].set_result(result)

    def _repair_terminals(self):
        if not self._terminal_repairs:
            return
        try:
            self.store.repair_terminals(self._terminal_repairs.items())
        except sqlite3.Error as exc:
            LOGGER.warning("trace_terminal_repair_deferred count=%s error_type=%s",
                           len(self._terminal_repairs), type(exc).__name__)
            return
        with self._lock:
            self._active -= len(self._terminal_repairs)
        self._terminal_repairs.clear()

    def _record_failed_write(self, item, exc):
        task, event, _, _, terminal, _ = item
        task.missing.append((event[2], type(exc).__name__))
        LOGGER.error("trace_write_failed task_id=%s event=%s error_type=%s",
                     task.id, event[2], type(exc).__name__)
        if terminal is not None:
            status, summary = terminal
            self._terminal_repairs[task.id] = (status, event[4], summary | {"missing": list(task.missing)})
        return "unavailable"

    def _write_batch(self, batch):
        if len(batch) > 1:
            for attempt in range(2):
                try:
                    with self.store.batch():
                        results = [self._write_event(item) for item in batch]
                    return results
                except (sqlite3.IntegrityError, ValueError, TypeError, KeyError, OverflowError):
                    # A malformed event can be isolated without losing its siblings.
                    break
                except sqlite3.Error as exc:
                    if attempt == 0 and self._can_retry(exc):
                        continue
                    return [self._record_failed_write(item, exc) for item in batch]
                except Exception as exc:
                    return [self._record_failed_write(item, exc) for item in batch]
        results = []
        for index, item in enumerate(batch):
            try:
                result = self._write_event(item, retry=True)
            except (sqlite3.IntegrityError, ValueError, TypeError, KeyError, OverflowError) as exc:
                result = self._record_failed_write(item, exc)
            except Exception as exc:
                results.extend(self._record_failed_write(pending, exc) for pending in batch[index:])
                break
            results.append(result)
        return results

    @staticmethod
    def _can_retry(exc):
        return getattr(exc, "sqlite_errorcode", 0) & 0xFF in (
            sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED, sqlite3.SQLITE_IOERR,
        )

    def _write_event(self, item, *, retry=False):
        task, event, _, admission, terminal, _ = item
        data, rows = json.loads(event[5])
        event = (*event[:5], data, rows, event[7])
        append = self._append if retry else self.store.append
        if terminal is None:
            return append(task.id, event, admission=admission)
        status, summary = terminal
        archive = "partial" if task.missing else "complete"
        summary = summary | {"missing": list(task.missing)}
        append(task.id, event, terminal=(status, archive, summary))
        return archive

    def _append(self, task_id, event, **options):
        try:
            return self.store.append(task_id, event, **options)
        except sqlite3.OperationalError as exc:
            code = getattr(exc, "sqlite_errorcode", 0) & 0xFF
            if not self._can_retry(exc):
                raise
            LOGGER.warning("trace_write_retry task_id=%s event=%s sqlite_code=%s",
                           task_id, event[2], code)
            # The stable key makes this both a commit check and a bounded retry.
            return self.store.append(task_id, event, **options)

    def start(self, task_id, question, attachment, *, upstream_run_id=None, upstream_call_id=None,
              **details):
        task = TaskRecorder(self, task_id)
        try:
            event = ("root", None, "task_start", "ok", self.clock(), details, (), (
                payload("question", question, text=True), payload("attachment", attachment, text=True),
                payload("request", details),
            ))
            future = self.enqueue(task, event, admission=(
                self.settings.retention_days, upstream_run_id, upstream_call_id))
        except (ValueError, TypeError, OverflowError) as exc:
            task.missing.append(("task_start", type(exc).__name__))
            LOGGER.warning("trace_invalid_event task_id=%s event=task_start error_type=%s",
                           task.id, type(exc).__name__)
            return task
        if future is not None:
            task.accepted = True
        return task


class TaskRecorder:
    def __init__(self, writer, task_id):
        self.writer = writer
        self.id = task_id
        self.accepted = False
        self.missing = []
        self._lock = Lock()
        self._terminal = None

    def observe(self, kind, *, parent="root", state="ok", data=None, rows=(), payloads=()):
        with self._lock:
            if self._terminal is not None:
                LOGGER.debug("trace_late_event task_id=%s event=%s", self.id, kind)
                return None
            if not self.accepted:
                return None
            event_id = uuid.uuid4().hex
            try:
                future = self.writer.enqueue(self, (event_id, parent, kind, state,
                    self.writer.clock(), data or {}, rows, payloads))
            except (ValueError, TypeError, OverflowError) as exc:
                self.missing.append((kind, type(exc).__name__))
                LOGGER.warning("trace_invalid_event task_id=%s event=%s", self.id, kind)
                return None
            return event_id if future is not None else None

    def seal(self, status, result=None, **summary):
        with self._lock:
            if self._terminal is None:
                if self.accepted:
                    try:
                        refs = (payload("result", result),) if result is not None else ()
                    except (ValueError, TypeError, OverflowError) as exc:
                        refs = ()
                        self.missing.append(("task_finish", type(exc).__name__))
                        LOGGER.warning("trace_invalid_event task_id=%s event=task_finish error_type=%s",
                                       self.id, type(exc).__name__)
                    self._terminal = self.writer.enqueue(self, ("terminal", "root", "task_finish", status,
                        self.writer.clock(), {}, (), refs), terminal=(status, {"schema_version": 1, **summary}))
                self._terminal_queued = self._terminal is not None
                if self._terminal is None:
                    self._terminal = Future()
                    self._terminal.set_result("unavailable")
            return self._terminal

    def submit_finish(self, status, result=None, **summary):
        self.seal(status, result, **summary)
        return "pending" if self._terminal_queued else "unavailable"

    async def finish(self, status, result=None, **summary):
        confirmation = asyncio.wrap_future(self.seal(status, result, **summary))
        try:
            return await asyncio.wait_for(asyncio.shield(confirmation), COMMIT_CONFIRMATION_SECONDS)
        except TimeoutError:
            LOGGER.warning("trace_confirmation_timeout task_id=%s", self.id)
            return "unavailable"
