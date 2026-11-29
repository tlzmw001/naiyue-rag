"""Small runtime records written off the MCP request path."""
from collections import Counter
from contextlib import closing, contextmanager
import json
import logging
import math
import os
import queue
import sqlite3
import threading
import time
from pathlib import Path
from uuid import uuid4

from ..core.trace_settings import DAY_US
from ..storage.trace_store import now_us, safe_path
from .history import cursor, decode_cursor, resolve_window, window_page

LOGGER = logging.getLogger(__name__)
SCHEMA = """
CREATE TABLE instances (
    instance_id TEXT PRIMARY KEY, started_us INTEGER NOT NULL,
    closed_us INTEGER, period REAL NOT NULL, retention_days INTEGER NOT NULL, settings TEXT NOT NULL
);
CREATE TABLE attempts (
    attempt_id TEXT PRIMARY KEY, instance_id TEXT NOT NULL, request_id TEXT NOT NULL,
    started_us INTEGER NOT NULL, ended_us INTEGER, elapsed_ms INTEGER, status TEXT, error_code TEXT,
    task_id TEXT, archive_status TEXT, source_count INTEGER, archived_sources INTEGER,
    sources_truncated INTEGER
);
CREATE INDEX attempts_recent ON attempts(ended_us DESC, attempt_id DESC);
CREATE INDEX attempts_elapsed ON attempts(elapsed_ms DESC, attempt_id DESC);
CREATE INDEX attempts_task ON attempts(task_id, request_id);
CREATE INDEX attempts_request ON attempts(request_id);
CREATE TABLE samples (
    instance_id TEXT NOT NULL, sampled_us INTEGER NOT NULL, load TEXT NOT NULL,
    dropped INTEGER NOT NULL, PRIMARY KEY(instance_id, sampled_us)
);
CREATE INDEX samples_recent ON samples(sampled_us DESC);
PRAGMA user_version=1;
"""


def db_path(settings):
    return safe_path(Path(settings.data_root) / "monitor.sqlite3")


class Monitor:
    def __init__(self, settings, model, sample):
        self.settings = settings
        self.sample = sample
        self.instance = uuid4().hex
        self.model = model
        self.started = now_us()
        self.buffer = queue.Queue(maxsize=2048)
        self.dropped = 0
        self.active = 0
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._write, daemon=True, name="rag-monitor-writer")

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join(self.settings.service.shutdown_timeout_seconds)
        if self.thread.is_alive():
            LOGGER.warning("monitor_shutdown_timeout")

    def submit(self, event):
        try:
            self.buffer.put_nowait(event)
        except queue.Full:
            self.dropped += 1
            if self.dropped == 1:
                LOGGER.warning("monitor_queue_full")

    def start(self, request_id):
        identity, created, tick = uuid4().hex, now_us(), time.monotonic()
        self.active += 1
        self.submit((identity, self.instance, request_id, created))
        return identity, created, tick

    def accept(self, attempt_id, request_id, created, task_id):
        self.submit((attempt_id, self.instance, request_id, created, task_id))

    def finish(self, attempt_id, request_id, created, elapsed, status, code, output):
        self.active -= 1
        sources = output.get("sources")
        self.submit((attempt_id, self.instance, request_id, created, now_us(), elapsed, status,
                     code, output.get("task_id"), output.get("archive_status"), output.get("source_count"),
                     len(sources) if sources is not None else None, output.get("sources_truncated")))

    def _write(self):
        period = self.settings.monitoring.sample_interval_seconds
        next_sample = 0
        last_clock = last_cpu = None
        db = None
        loss = 0
        try:
            while not self.stop.is_set() or not self.buffer.empty() or db is None:
                batch = []
                try:
                    if db is None:
                        path = db_path(self.settings)
                        path.parent.mkdir(parents=True, exist_ok=True)
                        db = sqlite3.connect(path, timeout=0.25)
                        db.execute("PRAGMA journal_mode=WAL")
                        version, = db.execute("PRAGMA user_version").fetchone()
                        if version == 0:
                            db.execute("BEGIN IMMEDIATE")
                            if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                                for statement in SCHEMA.split(";"):
                                    if statement.strip():
                                        db.execute(statement)
                            db.commit()
                        elif version != 1:
                            raise ValueError("monitor_unknown_schema")
                        with db:
                            db.execute("INSERT OR IGNORE INTO instances VALUES(?,?,?,?,?,?)",
                                       (self.instance, self.started, None, period, self.settings.trace.retention_days,
                                        json.dumps({"model": self.model, "agent": self.settings.agent.parameters(),
                                                    "retrieval": self.settings.retrieval.to_dict()})))
                    try:
                        batch.append(self.buffer.get(timeout=min(0.1, period)))
                    except queue.Empty:
                        pass
                    while len(batch) < 100:
                        try:
                            batch.append(self.buffer.get_nowait())
                        except queue.Empty:
                            break
                    with db:
                        for event in batch:
                            if len(event) == 4:
                                db.execute("""INSERT OR IGNORE INTO attempts
                                    (attempt_id,instance_id,request_id,started_us) VALUES(?,?,?,?)""", event)
                            elif len(event) == 5:
                                db.execute("""INSERT INTO attempts
                                    (attempt_id,instance_id,request_id,started_us,task_id) VALUES(?,?,?,?,?)
                                    ON CONFLICT(attempt_id) DO UPDATE SET task_id=excluded.task_id
                                    WHERE attempts.ended_us IS NULL""", event)
                            else:
                                db.execute("""INSERT OR REPLACE INTO attempts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", event)
                        clock = time.monotonic()
                        if clock >= next_sample:
                            cpu = time.process_time()
                            data = {"agent_inflight": self.active, **self.sample()}
                            data["cpu_percent"] = None if last_clock is None else 100 * (cpu-last_cpu) / (clock-last_clock)
                            data["rss_bytes"] = _rss_bytes()
                            stamp = now_us()
                            db.execute("INSERT INTO samples VALUES(?,?,?,?)",
                                       (self.instance, stamp, json.dumps(data), loss + self.dropped))
                            self._prune(db, stamp)
                            last_clock, last_cpu, next_sample = clock, cpu, clock + period
                except (OSError, sqlite3.Error, ValueError) as error:
                    loss += len(batch) or 1
                    LOGGER.warning("monitor_write_failed error_type=%s", type(error).__name__)
                    if db is not None:
                        db.close()
                    db = None
                    if self.stop.wait(1):
                        break
                if self.stop.is_set() and self.buffer.empty():
                    break
            if db is not None:
                with db:
                    db.execute("UPDATE instances SET closed_us=? WHERE instance_id=?", (now_us(), self.instance))
        except (OSError, sqlite3.Error) as error:
            LOGGER.warning("monitor_close_failed error_type=%s", type(error).__name__)
        finally:
            if db is not None:
                db.close()

    def _prune(self, db, stamp):
        db.execute("""DELETE FROM attempts WHERE attempt_id IN (
            SELECT a.attempt_id FROM attempts a JOIN instances i USING(instance_id)
            WHERE COALESCE(a.ended_us, max(a.started_us,COALESCE(i.closed_us,
                (SELECT max(s.sampled_us) FROM samples s WHERE s.instance_id=i.instance_id),a.started_us)))
                + i.retention_days*? <= ? LIMIT 100)""", (DAY_US, stamp))
        db.execute("""DELETE FROM samples WHERE (instance_id,sampled_us) IN (
            SELECT s.instance_id,s.sampled_us FROM samples s JOIN instances i USING(instance_id)
            WHERE s.sampled_us+i.retention_days*? <= ? LIMIT 100)""", (DAY_US, stamp))
        db.execute("""DELETE FROM instances WHERE instance_id IN (
            SELECT i.instance_id FROM instances i WHERE i.started_us+i.retention_days*? <= ?
            AND NOT EXISTS(SELECT 1 FROM samples s WHERE s.instance_id=i.instance_id)
            AND NOT EXISTS(SELECT 1 FROM attempts a WHERE a.instance_id=i.instance_id) LIMIT 100)""",
                   (DAY_US, stamp))


def _rss_bytes():
    if not os.path.exists("/proc/self/statm"):
        return None
    try:
        return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError) as error:
        LOGGER.warning("monitor_rss_unavailable error_type=%s", type(error).__name__)
        return None


ATTEMPT_FROM = """FROM attempts a JOIN instances i USING(instance_id)
    WHERE COALESCE(a.ended_us, max(a.started_us,COALESCE(i.closed_us,
        (SELECT max(s.sampled_us) FROM samples s WHERE s.instance_id=i.instance_id),a.started_us)))
        + i.retention_days*? > ?"""
SORT = {"recent": "COALESCE(ended_us, a.started_us)", "slow": "COALESCE(elapsed_ms, 0)"}


def _p95(sorted_values):
    if not sorted_values:
        return None
    return sorted_values[math.ceil(.95 * len(sorted_values)) - 1]


class RuntimeReader:
    def __init__(self, settings):
        self.path = db_path(settings)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(safe_path(self.path).as_uri() + "?mode=ro", uri=True, timeout=.25)) as db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN")
            if db.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise ValueError("monitor_unknown_schema")
            yield db

    def attempts(self, *, limit=50, raw_cursor=None, request_id=None, task_id=None, status=None,
                 min_ms=None, sort="recent", from_us=None, to_us=None):
        if sort not in SORT:
            raise ValueError("monitor_invalid_sort")
        start, end = resolve_window(from_us, to_us, raw_cursor, now=now_us(), minutes=60)
        filters = [request_id, task_id, status, min_ms, sort, start, end]
        position, identity = decode_cursor(raw_cursor, filters)
        if not self.path.exists():
            return window_page([], limit, start, end, None)
        field = SORT[sort]  # server-defined SQL expression
        with self.connect() as db:
            rows = [dict(row) for row in db.execute(f"""SELECT a.*, {field} AS position {ATTEMPT_FROM}
                AND ((ended_us>=? AND ended_us<?) OR
                     (ended_us IS NULL AND ((a.started_us>=? AND a.started_us<?) OR ? IS NOT NULL OR ? IS NOT NULL)))
                AND (? IS NULL OR request_id=?) AND (? IS NULL OR task_id=?)
                AND (? IS NULL OR COALESCE(status,'unfinished')=?) AND (? IS NULL OR elapsed_ms>=?)
                AND (? IS NULL OR ({field},attempt_id)<(?,?))
                ORDER BY position DESC, attempt_id DESC LIMIT ?""",
                (DAY_US, now_us(), start, end, start, end, request_id, task_id, request_id, request_id,
                 task_id, task_id, status, status, min_ms, min_ms, position, position, identity, limit + 1))]
        return window_page(rows, limit, start, end, lambda row: cursor(filters, row["position"], row["attempt_id"]))

    def detail(self, attempt_id):
        if self.path.exists():
            with self.connect() as db:
                row = db.execute(f"SELECT a.*,i.settings {ATTEMPT_FROM} AND attempt_id=?",
                                 (DAY_US, now_us(), attempt_id)).fetchone()
                if row:
                    return dict(row) | {"settings": json.loads(row["settings"])}
        raise ValueError("monitor_attempt_not_found")

    def overview(self, minutes=60, from_us=None, to_us=None):
        now = now_us()
        start, end = resolve_window(from_us, to_us, None, now=now, minutes=minutes)
        duration = (end - start) / 60_000_000
        step = (1 if duration <= 15 else 5 if duration <= 60 else 60 if duration <= 1440 else 360) * 60_000_000
        result = {"from_us": start, "to_us": end, "bucket_us": step, "counts": {}, "sample_count": 0,
                  "total": 0, "coverage": "unknown", "covered_to_us": None, "percentiles": {}, "buckets": [],
                  "latest": None, "archive_counts": {}, "slow": []}
        if not self.path.exists():
            return result
        with self.connect() as db:
            rows = db.execute(f"""SELECT ended_us, elapsed_ms, status, archive_status, task_id {ATTEMPT_FROM}
                AND ended_us>=? AND ended_us<? ORDER BY elapsed_ms""", (DAY_US, now_us(), start, end))
            counts = Counter()
            archives = Counter()
            buckets = {}
            elapsed = []
            bucket_elapsed = {}
            for row in rows:
                counts[row["status"]] += 1
                archives[row["archive_status"] or "unavailable"] += 1
                bucket = start + ((row["ended_us"] - start) // step) * step
                buckets.setdefault(bucket, Counter())[row["status"]] += 1
                if row["task_id"] is not None and row["elapsed_ms"] is not None:
                    elapsed.append(row["elapsed_ms"])
                    bucket_elapsed.setdefault(bucket, []).append(row["elapsed_ms"])
            sample = db.execute("""SELECT s.*,i.closed_us,i.period,i.settings FROM samples s
                JOIN instances i USING(instance_id) WHERE s.sampled_us+i.retention_days*? > ?
                ORDER BY sampled_us DESC LIMIT 1""", (DAY_US, now_us())).fetchone()
            covered_end = end
            if (sample is not None and sample["closed_us"] is None
                    and start < sample["sampled_us"] < end
                    and sample["sampled_us"] >= now - sample["period"] * 3_000_000):
                covered_end = sample["sampled_us"]
            coverage = db.execute("""WITH relevant AS (
                    SELECT instance_id, sampled_us, period, dropped,
                        lag(sampled_us) OVER(PARTITION BY instance_id ORDER BY sampled_us) AS prior
                    FROM samples JOIN instances USING(instance_id)
                    WHERE sampled_us BETWEEN ?-period*3000000 AND ?+period*3000000
                ) SELECT instance_id FROM relevant GROUP BY instance_id
                    HAVING min(sampled_us)<=? AND max(sampled_us)>=?
                    AND max(dropped)=0 AND max(COALESCE(sampled_us-prior,0)-period*3000000)<=0
                """, (start, covered_end, start, covered_end)).fetchall()
        if len(coverage) == 1:
            result["covered_to_us"] = covered_end
            result["coverage"] = "observed" if covered_end == end else "partial"
        if sample is not None:
            result["latest"] = dict(sample) | {"load": json.loads(sample["load"]), "settings": json.loads(sample["settings"]),
                "stale": sample["closed_us"] is not None or now_us() - sample["sampled_us"] > sample["period"] * 3_000_000}
        result.update(counts=dict(counts), sample_count=len(elapsed), total=sum(counts.values()),
                      archive_counts=dict(archives),
                      percentiles={f"p{k}": elapsed[math.ceil(k * len(elapsed) / 100) - 1]
                                   for k in (50, 95, 99)} if elapsed else {},
                      buckets=[{"at_us": at, "counts": dict(buckets.get(at, {})) if
                                        (at in buckets or (result["covered_to_us"] is not None
                                                           and min(at + step, end) <= result["covered_to_us"])) else None,
                                "p95_ms": _p95(bucket_elapsed.get(at, []))}
                               for at in range(start, end, step)]
                              if buckets or result["covered_to_us"] is not None else [])
        result["slow"] = self.attempts(limit=8, sort="slow", from_us=start, to_us=end)["items"]
        return result
