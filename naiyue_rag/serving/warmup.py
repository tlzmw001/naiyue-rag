"""Process-local startup readiness and history, with no I/O under the status lock."""
from contextvars import ContextVar
import json
import logging
import math
import os
from pathlib import Path
import tempfile
import threading
import time

from ..core.errors import StorageError
from .control import RetrievalError

# Both online entry points already route uvicorn error logs to the host journal.
LOGGER = logging.getLogger("uvicorn.error.naiyue_warmup")
LOGGER.setLevel(logging.INFO)
online_request = ContextVar("retrieval_online_request", default=False)
pin_empty = ContextVar("startup_empty_snapshot", default=False)


def warmup_error(snapshot):
    state = snapshot["state"]
    if state == "failed":
        return dict(code="retrieval_warmup_failed", message="知识库预热失败，请查看服务日志。",
                    stage=snapshot["stage"], cause_code=snapshot["cause_code"])
    seconds = snapshot["retry_after_seconds"]
    minutes = (seconds + 59) // 60
    remaining = snapshot["estimated_remaining_seconds"]
    message = (f"知识库正在预热，预计还需 {minutes} 分钟，请届时重试。" if remaining is not None else
               f"知识库仍在预热，已超过预计，建议 {minutes} 分钟后查看或重试。")
    return dict(code="retrieval_warming_up", message=message, retry_after_seconds=seconds,
                estimated_remaining_seconds=remaining)


class StartupWarmup:
    def __init__(self, settings, data_root, role, fingerprint, slots):
        self.settings = settings
        self.role = role
        self.path = Path(data_root) / "runtime" / "warmup" / f"{role}.json"
        self.fingerprint = fingerprint
        self.slots = slots
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.state = "disabled"
        self.active = None
        self.cause = None
        self.started = self.ended = None
        self.stage = None
        self.slots_ready = 0
        self.phase_started = None
        self.history = None
        self.thread = None
        self.publication_generation = 0

    def begin(self):
        self.state = "warming"
        self.started = self.phase_started = time.monotonic()
        self.ended = self.cause = self.history = None
        self.stage = "index"
        self.slots_ready = 0

    def snapshot(self):
        with self.lock:
            now = time.monotonic()
            elapsed = None if self.started is None else (self.ended if self.ended is not None else now) - self.started
            estimate = retry = source = None
            if self.state == "warming":
                total = self.settings.initial_estimate_seconds
                remaining = total - elapsed
                phase_remaining = remaining
                source = "initial"
                if self.history is not None:
                    total = self.history["total_seconds"]
                    durations = [self.history["index_seconds"], *self.history["slot_seconds"]]
                    index = 0 if self.stage == "index" else 1 + self.slots_ready
                    if index < len(durations):
                        phase_remaining = durations[index] - (now - self.phase_started)
                        remaining = phase_remaining + sum(durations[index + 1:])
                    else:
                        phase_remaining = remaining = total - elapsed
                    source = "history"
                if phase_remaining <= 0 or remaining <= 0 or elapsed >= total:
                    retry, source = max(1, math.ceil(total / 4)), "overrun"
                else:
                    estimate = retry = math.ceil(remaining)
            return dict(state=self.state, stage=self.stage, slots_ready=self.slots_ready,
                        slots_total=self.slots, elapsed_seconds=elapsed, estimate_source=source,
                        estimated_remaining_seconds=estimate, retry_after_seconds=retry, cause_code=self.cause,
                        prepared_revision=self.active.revision if self.state == "ready" else None)

    def _read_sample(self, active):
        if active is None:
            return None
        try:
            with self.path.open("rb") as sample:
                data = sample.read(65537)
            if len(data) > 65536:
                raise ValueError()
            raw = json.loads(data)
            if type(raw) is not dict or set(raw) != {"schema", "fingerprint", "revision", "documents", "chunks", "slots",
                            "index_seconds", "slot_seconds", "total_seconds"}:
                raise ValueError()
            if type(raw["schema"]) is not int or raw["schema"] != 1 or type(raw["fingerprint"]) is not str:
                raise ValueError()
            if any(type(raw[k]) is not int or raw[k] < 0 for k in ("revision", "documents", "chunks", "slots")):
                raise ValueError()
            if type(raw["slot_seconds"]) is not list or len(raw["slot_seconds"]) != raw["slots"]:
                raise ValueError()
            if any(type(n) not in (int, float) or not math.isfinite(n) or n < 0
                   for n in (raw["index_seconds"], raw["total_seconds"], *raw["slot_seconds"])):
                raise ValueError()
            if raw["total_seconds"] <= 0 or sum(raw["slot_seconds"]) + raw["index_seconds"] > raw["total_seconds"]:
                raise ValueError()
            if raw["fingerprint"] != self.fingerprint or raw["slots"] != self.slots:
                return None
            if any(abs(raw[k] - n) * 5 > raw[k] for k, n in
                   (("documents", active.version.document_count), ("chunks", active.version.chunk_count))):
                return None
            return raw
        except FileNotFoundError:
            return None
        except (OSError, OverflowError, TypeError, ValueError, KeyError):
            LOGGER.warning("retrieval_warmup_history_invalid role=%s", self.role)
            return None

    def _write_sample(self, active, index_seconds, slot_seconds, elapsed):
        temporary = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", dir=self.path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(dict(schema=1, fingerprint=self.fingerprint, revision=active.revision,
                               documents=active.version.document_count, chunks=active.version.chunk_count,
                               slots=self.slots, index_seconds=index_seconds, slot_seconds=slot_seconds,
                               total_seconds=elapsed), stream, allow_nan=False)
            os.replace(temporary, self.path)
        except (OSError, ValueError):
            LOGGER.warning("retrieval_warmup_history_write_failed role=%s", self.role)
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    LOGGER.warning("retrieval_warmup_history_cleanup_failed role=%s", self.role)

    def start(self, engine, *, observed_state=None, active=None, after_sync=False):
        with self.lock:
            if self.stop.is_set() or (observed_state is not None and self.state != observed_state):
                return
            if after_sync:
                if self.state == "warming":
                    if self.active != active:
                        self.publication_generation += 1
                    return self.thread
                if self.state == "ready" and active == self.active:
                    return
            elif self.state != (observed_state or "disabled") or (
                observed_state and (active is None or active == self.active)
            ):
                return
            # The slots outlive index revisions. Reopening an already ready slot
            # could compete with a user request still finishing on the previous revision.
            prepared_slots = self.slots_ready if self.state == "ready" else 0
            self.begin()
            self.slots_ready = prepared_slots
            self.thread = threading.Thread(target=self._run, args=(engine, prepared_slots), daemon=True,
                                           name=f"nyr-warmup-{self.role}")
            try:
                self.thread.start()
            except RuntimeError:
                self.thread = None
                self.state, self.cause = "failed", "retrieval_worker_failed"
                self.ended = time.monotonic()
                LOGGER.error("retrieval_warmup_start_failed role=%s", self.role)
            return self.thread

    def _run(self, engine, prepared_slots):
        from .control import RequestControl

        initial_round = True
        slot_seconds = [0.0] * prepared_slots
        busy_delay = 0.05
        control = RequestControl(math.inf)
        control.cancelled = self.stop
        LOGGER.info("retrieval_warmup_started role=%s slots=%s", self.role, self.slots)
        try:
            with control.use():
                while True:
                    control.check()
                    with self.lock:
                        self.stage = "index"
                        self.phase_started = time.monotonic()
                        index_started = self.phase_started
                        generation = self.publication_generation
                    try:
                        active = engine.read_active()
                        history = self._read_sample(active) if initial_round else None
                        with self.lock:
                            self.active = active
                            self.history = history
                            if active is None and generation != self.publication_generation:
                                continue
                            if active is None and not self.stop.is_set():
                                self.state, self.stage, self.ended = "empty", None, time.monotonic()
                        if active is None:
                            LOGGER.info("retrieval_warmup_empty role=%s", self.role)
                            return
                        with engine.prepare_index(active):
                            index_seconds = time.monotonic() - index_started
                            with self.lock:
                                self.stage = "slots"
                            for slot in range(len(slot_seconds), self.slots):
                                control.check()
                                tick = time.monotonic()
                                with self.lock:
                                    self.phase_started = tick
                                engine.prepare_slot(slot)
                                slot_seconds.append(time.monotonic() - tick)
                                with self.lock:
                                    self.slots_ready = len(slot_seconds)
                        control.check()
                        stable = engine.prepared_index_is_current(active)
                    except StorageError as error:
                        if error.code == "catalog_revision_conflict":
                            # The active pointer advanced between reading it
                            # and acquiring the version's retention lock.
                            initial_round = False
                            continue
                        if error.code != "catalog_busy":
                            raise
                        if busy_delay == 0.05:
                            LOGGER.info("retrieval_warmup_catalog_busy role=%s", self.role)
                        self.stop.wait(busy_delay)
                        busy_delay = min(2.0, busy_delay * 2)
                        initial_round = False
                        continue
                    except RetrievalError as error:
                        if error.code != "retrieval_resources_changed":
                            raise
                        stable = False
                    if stable:
                        with self.lock:
                            if self.stop.is_set():
                                return
                            if generation == self.publication_generation:
                                self.state, self.stage, self.ended = "ready", None, time.monotonic()
                                elapsed = self.ended - self.started
                                break
                    initial_round = False
            LOGGER.info("retrieval_warmup_ready role=%s revision=%s index_seconds=%s slot_seconds=%s elapsed_seconds=%s",
                        self.role, active.revision, index_seconds, slot_seconds, elapsed)
            if initial_round and not prepared_slots:
                self._write_sample(active, index_seconds, slot_seconds, elapsed)
        except Exception as error:
            code = getattr(error, "code", None)
            from ..core.encoding_report import ERROR_CODES
            from ..reranking.report import CODES as RERANK_CODES
            if not isinstance(code, str) or code not in ERROR_CODES | RetrievalError.CODES | StorageError.CODES | RERANK_CODES:
                code = "retrieval_worker_failed"
            with self.lock:
                if self.stop.is_set():
                    return
                self.state, self.cause, self.ended = "failed", code, time.monotonic()
            LOGGER.error("retrieval_warmup_failed role=%s stage=%s code=%s", self.role, self.stage, code)

    def stop_admission(self):
        with self.lock:
            self.stop.set()
            self.state = "stopping"
            return self.thread
