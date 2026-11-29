"""Transactional trace storage and offline readers."""

from contextlib import closing, contextmanager, ExitStack, nullcontext
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import time
import uuid

from ..core.trace_settings import DAY_US
from .trace_lock import TraceBusy, live_owner, lock_path, writer_lock
from .trace_schema import SCHEMA, SCHEMA_VERSION


def now_us():
    return time.time_ns() // 1000


def json_text(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest_for(format, content):
    return hashlib.sha256(format.encode("ascii") + b"\0" + content).hexdigest()


def safe_path(path):
    path = Path(path).absolute()
    if path.resolve() != path or any(
        path.with_name(path.name + suffix).is_symlink() for suffix in ("-wal", "-shm", "-journal", ".lock")
    ):
        raise ValueError("trace_unsafe_path")
    return path


@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    with db:
        yield


def check_schema(db):
    if db.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
        raise ValueError("trace_unknown_schema")


class TraceStore:
    def __init__(self, path, *, clock=now_us):
        self.path = Path(path)
        self.clock = clock
        self.owner = uuid.uuid4().hex

    def __enter__(self):
        self.path = safe_path(self.path)
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with ExitStack() as stack:
            lock = stack.enter_context(writer_lock(lock_path(self.path)))
            lock.seek(1)
            lock.truncate()
            if not self.path.exists():
                with os.fdopen(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb"):
                    pass
            db = stack.enter_context(closing(sqlite3.connect(self.path, timeout=0.25)))
            db.execute("PRAGMA foreign_keys = ON")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0 and not db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                with db:
                    db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + "\nCOMMIT;")
            check_schema(db)
            if db.execute("PRAGMA journal_mode = WAL").fetchone()[0] != "wal":
                raise ValueError("trace_wal_unavailable")
            self.db = db
            with transaction(db):
                db.execute("""UPDATE tasks SET run_status='interrupted', archive_status='partial',
                    finished_us=last_activity_us, expires_us=last_activity_us+retention_days_snapshot*?,
                    summary_json=? WHERE run_status='running'""",
                    (DAY_US, json_text({"schema_version": 1, "stop_reason": "host_interrupted",
                                      "missing": [["task_finish", "host_interrupted"]]})))
            lock.write(self.owner.encode("ascii"))
            self._stack = stack.pop_all()
        return self

    def __exit__(self, *exc):
        return self._stack.__exit__(*exc)

    def batch(self):
        return transaction(self.db)

    def append(self, task_id, event, admission=None, terminal=None):
        db = self.db
        event_id, parent, kind, state, at, data, rows, payloads = event
        refs = []
        for role, ordinal, format, body in payloads:
            content = body.encode("utf-8") if isinstance(body, str) else body
            refs.append((role, ordinal, format, digest_for(format, content), content))
        signature = digest_for("event", json_text(
            [parent, kind, state, at, data, rows, [r[:4] for r in refs], admission, terminal]
        ).encode())
        with (nullcontext() if db.in_transaction else transaction(db)):
            previous = db.execute("SELECT seq,batch_digest FROM events WHERE task_id=? AND event_id=?",
                                  (task_id, event_id)).fetchone()
            if previous:
                if previous[1] != signature:
                    raise ValueError("trace_event_conflict")
                return previous[0]
            if admission is not None:
                days, upstream_run, upstream_call = admission
                db.execute("""INSERT INTO tasks(task_id,owner_run,upstream_run_id,upstream_call_id,
                    created_us,last_activity_us,retention_days_snapshot,run_status,archive_status)
                    VALUES(?,?,?,?,?,?,?,'running','recording')""",
                    (task_id, self.owner, upstream_run, upstream_call, at, at, days))
            task = db.execute("SELECT run_status FROM tasks WHERE task_id=?",(task_id,)).fetchone()
            if not task or task[0] != "running":
                raise ValueError("trace_task_not_running")
            seq = db.execute("SELECT coalesce(max(seq),0)+1 FROM events WHERE task_id=?",
                             (task_id,)).fetchone()[0]
            db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)",
                       (task_id,event_id,seq,parent,kind,state,at,json_text(data),signature))
            for rank,c in enumerate(rows,1):
                db.execute("INSERT INTO candidates VALUES(?,?,?,?,?,?,?,?,?)",
                           (task_id,event_id,rank,c["document_id"],c["chunk_id"],c["source_path"],
                            c["source_sha256"],json_text(c["location"]),json_text(c["scores"])))
            for role, ordinal, format, key, body in refs:
                db.execute("INSERT INTO payloads VALUES(?,?,?,?) ON CONFLICT(digest) DO NOTHING",
                           (key, format, len(body), body))
                db.execute("INSERT INTO payload_refs VALUES(?,?,?,?,?)",
                           (task_id,event_id,role,ordinal,key))
            db.execute("UPDATE tasks SET last_activity_us=max(last_activity_us,?) WHERE task_id=?",
                       (at,task_id))
            if kind == "snapshot":
                db.execute("UPDATE tasks SET revision=?, bundle_id=? WHERE task_id=?",
                           (data.get("revision"),data.get("bundle_id"),task_id))
            if terminal is not None:
                status, archive, summary = terminal
                db.execute("""UPDATE tasks SET run_status=?, archive_status=?, summary_json=?,
                    finished_us=?, expires_us=?+retention_days_snapshot*? WHERE task_id=?""",
                    (status,archive,json_text(summary),at,at,DAY_US,task_id))
        return seq

    def repair_terminals(self, repairs):
        with transaction(self.db):
            self.db.executemany("""UPDATE tasks SET run_status=?, archive_status='partial',
                summary_json=?, finished_us=?, expires_us=?+retention_days_snapshot*?
                WHERE task_id=? AND run_status='running'""",
                ((status, json_text(summary), at, at, DAY_US, task_id)
                 for task_id, (status, at, summary) in repairs))

    def _delete(self, ids):
        db = self.db
        keys = {key for task_id in ids for (key,) in db.execute(
            "SELECT DISTINCT digest FROM payload_refs WHERE task_id=?", (task_id,))}
        db.executemany("DELETE FROM tasks WHERE task_id=?", ((task_id,) for task_id in ids))
        removed = db.executemany("""DELETE FROM payloads WHERE digest=? AND NOT EXISTS
            (SELECT 1 FROM payload_refs WHERE digest=?)""", ((key,key) for key in keys)).rowcount
        return {"tasks": len(ids), "payloads": removed}

    def delete_task(self, task_id):
        with transaction(self.db):
            row = self.db.execute("SELECT run_status FROM tasks WHERE task_id=?", (task_id,)).fetchone()
            if row is None:
                return {"status": "absent", "tasks": 0, "payloads": 0}
            if row[0] == "running":
                raise TraceBusy()
            return {"status": "deleted", **self._delete([task_id])}

    def prune_expired(self, now, batch_size):
        _page_limit(batch_size, maximum=(1 << 31) - 1)
        with transaction(self.db):
            ids = [row[0] for row in self.db.execute("""SELECT task_id FROM tasks WHERE expires_us<=?
                ORDER BY expires_us,task_id LIMIT ?""", (now,batch_size))]
            return self._delete(ids)


def _page_limit(limit, maximum=1000):
    if type(limit) is not int or not 0 < limit <= maximum:
        raise ValueError("trace_invalid_limit")
    return limit


def _decode(row, columns):
    item = dict(row)
    for key in columns:
        item[key.removesuffix("_json")] = json.loads(item.pop(key))
    return item


class TraceReader:
    def __init__(self, path, *, clock=now_us):
        self.path = Path(path)
        self.clock = clock

    @contextmanager
    def snapshot(self):
        path = safe_path(self.path)
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0.25)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("BEGIN")
            check_schema(db)
            owner = live_owner(path)
            yield db, self.clock(), owner

    def _visible(self, db, task_id, now, owner):
        row = db.execute("SELECT * FROM tasks WHERE task_id=?", (task_id,)).fetchone()
        if row is None or (row["expires_us"] is not None and row["expires_us"] <= now):
            raise ValueError("trace_task_not_found")
        if row["run_status"] == "running" and row["owner_run"] != owner:
            raise ValueError("trace_recovery_required")
        return _decode(row, ("summary_json",))

    def list_tasks(self, cursor=None, limit=50, filters=None):
        filters = {} if filters is None else filters
        if set(filters) - {"run_status", "upstream_run_id", "upstream_call_id"}:
            raise ValueError("trace_invalid_filter")
        created, task = cursor if cursor is not None else (None,None)
        limit = _page_limit(limit)
        with self.snapshot() as (db,now,owner):
            items = [_decode(r, ("summary_json",)) for r in db.execute("""SELECT * FROM tasks
                WHERE (expires_us>? OR (expires_us IS NULL AND owner_run=?))
                AND (? IS NULL OR (created_us,task_id)<(?,?))
                AND (? IS NULL OR run_status=?) AND (? IS NULL OR upstream_run_id=?)
                AND (? IS NULL OR upstream_call_id=?)
                ORDER BY created_us DESC,task_id DESC LIMIT ?""",
                (now,owner,created,created,task,*[filters.get(k) for k in
                 ("run_status","run_status","upstream_run_id","upstream_run_id",
                  "upstream_call_id","upstream_call_id")],limit+1))]
        page = items[:limit]
        return {"items": page, "next_cursor": (page[-1]["created_us"],page[-1]["task_id"])
                if len(items)>limit else None}

    def _task(self, db, task_id, now, owner):
        item = self._visible(db,task_id,now,owner)
        events = [_decode(e, ("data_json",)) for e in db.execute(
            "SELECT * FROM events WHERE task_id=? ORDER BY seq", (task_id,))]
        for event in events:
            event["refs"] = [dict(r) for r in db.execute("""SELECT ref.event_id,ref.role,ref.ordinal,
                ref.digest,p.format,p.byte_count FROM payload_refs ref JOIN payloads p USING(digest)
                WHERE ref.task_id=? AND ref.event_id=? ORDER BY ref.role,ref.ordinal""",
                (task_id,event["event_id"]))]
        item["events"] = events
        return item

    def read_task(self, task_id):
        with self.snapshot() as (db,now,owner):
            return self._task(db,task_id,now,owner)

    def read_stage(self, task_id, stage_event_id, cursor=None, limit=100):
        limit = _page_limit(limit)
        if cursor is not None and (type(cursor) is not int or cursor < 0):
            raise ValueError("trace_invalid_cursor")
        with self.snapshot() as (db,now,owner):
            self._visible(db,task_id,now,owner)
            event = db.execute("SELECT * FROM events WHERE task_id=? AND event_id=?",
                               (task_id,stage_event_id)).fetchone()
            if not event:
                raise ValueError("trace_event_not_found")
            rows = [_decode(r, ("location_json","scores_json")) for r in db.execute(
                """SELECT * FROM candidates WHERE task_id=? AND stage_event_id=? AND rank>?
                   ORDER BY rank LIMIT ?""", (task_id,stage_event_id,cursor or 0,limit+1))]
            return {"event":_decode(event, ("data_json",)), "items":rows[:limit],
                    "next_cursor":rows[limit-1]["rank"] if len(rows)>limit else None}

    def _payload(self, db, task_id, ref):
        row = db.execute("""SELECT p.* FROM payload_refs r JOIN payloads p USING(digest)
            WHERE r.task_id=? AND r.event_id=? AND r.role=? AND r.ordinal=?""",
            (task_id,ref["event_id"],ref["role"],ref["ordinal"])).fetchone()
        if not row:
            raise ValueError("trace_payload_not_found")
        body = row["content"]
        if (len(body)!=row["byte_count"] or digest_for(row["format"],body)!=row["digest"]
                or ("digest" in ref and ref["digest"]!=row["digest"])):
            raise ValueError("trace_payload_corrupt")
        return body

    def read_payload(self, task_id, ref):
        with self.snapshot() as (db,now,owner):
            self._visible(db,task_id,now,owner)
            return self._payload(db,task_id,ref)
