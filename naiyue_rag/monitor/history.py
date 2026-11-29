"""Read archived events and ranks without rebuilding or opening the index."""
import hashlib
import json

from ..storage.trace_store import TraceReader, _decode, now_us
from ..core.trace_settings import DAY_US

STAGES = ("dense", "sparse", "fusion", "rerank_output", "final")
PRIVATE_KEYS = {"api_key", "api_key_env", "authorization", "access_token", "password",
                "token", "sync_token", "extra_body", "headers", "base_url"}


def public_json(value):
    if isinstance(value, dict):
        return {key: public_json(item) for key, item in value.items() if key.lower() not in PRIVATE_KEYS}
    if isinstance(value, list):
        return [public_json(item) for item in value]
    return value


def page_result(rows, limit, key):
    return {"items": rows[:limit], "next_cursor": key(rows[limit - 1]) if len(rows) > limit else None}


def cursor_key(filters):
    return hashlib.sha256(json.dumps(filters, sort_keys=True).encode()).hexdigest()[:20]


def decode_cursor(value, filters):
    if value is None:
        return None, None
    _, _, token = value.partition("/")
    key, _, suffix = token.partition(":")
    number, _, item = suffix.partition(":")
    if key != cursor_key(filters) or not item or len(number) > 19 or not number.isascii() or not number.isdigit():
        raise ValueError("monitor_invalid_cursor")
    position = int(number)
    if position > 2**63 - 1:
        raise ValueError("monitor_invalid_cursor")
    return position, item


def cursor(filters, value, item):
    return f"{cursor_key(filters)}:{value}:{item}"


def resolve_window(start, end, value, *, now, minutes):
    if value is not None:
        bounds, _, _ = value.partition("/")
        if start is None and end is None:
            left, _, right = bounds.partition("-")
            if any(not part.isascii() or not part.isdecimal() or len(part) > 19 for part in (left, right)):
                raise ValueError("monitor_invalid_cursor")
            start, end = int(left), int(right)
        if bounds != f"{start}-{end}":
            raise ValueError("monitor_invalid_cursor")
    if start is None and end is None:
        end = now + 1
        start = max(0, end - minutes * 60_000_000)
    if start is None or end is None or not 0 <= start < end <= 2**63 - 1 or end - start > 7 * DAY_US:
        raise ValueError("monitor_invalid_window")
    return start, end


def window_page(rows, limit, start, end, key):
    return page_result(rows, limit, lambda row: f"{start}-{end}/" + key(row)) | {"from_us": start, "to_us": end}


class History(TraceReader):
    def tasks(self, limit, raw_cursor, filters):
        start, end = resolve_window(filters["from_us"], filters["to_us"], raw_cursor, now=now_us(), minutes=10080)
        filters = filters | {"from_us": start, "to_us": end}
        when, item = decode_cursor(raw_cursor, filters)
        if not self.path.exists():
            return window_page([], limit, start, end, None)
        with self.snapshot() as (db, now, owner):
            rows = [_decode(row, ("summary_json",)) for row in db.execute("""
                SELECT task_id, upstream_call_id, created_us, finished_us, run_status,
                       archive_status, revision, summary_json
                FROM tasks WHERE (expires_us>? OR (expires_us IS NULL AND owner_run=?))
                AND created_us>=? AND created_us<?
                AND (? IS NULL OR (created_us,task_id)<(?,?))
                AND (? IS NULL OR task_id=?) AND (? IS NULL OR upstream_call_id=?)
                AND (? IS NULL OR run_status=?)
                ORDER BY created_us DESC,task_id DESC LIMIT ?""",
                (now, owner, start, end, when, when, item,
                 *[filters[key] for key in ("task_id", "task_id", "request_id", "request_id",
                                            "status", "status")], limit + 1))]
        return window_page(rows, limit, start, end, lambda row: cursor(filters, row["created_us"], row["task_id"]))

    def events(self, task_id, offset, limit):
        with self.snapshot() as (db, now, owner):
            task = self._visible(db, task_id, now, owner)
            rows = [_decode(row, ("data_json",)) for row in db.execute(
                """SELECT event_id,seq,parent_id,kind,state,occurred_us,data_json
                   FROM events WHERE task_id=? AND seq>? ORDER BY seq LIMIT ?""",
                (task_id, offset, limit + 1))]
            pinned = [_decode(row, ("data_json",)) for row in db.execute(
                """SELECT event_id,seq,parent_id,kind,state,occurred_us,data_json
                   FROM events WHERE task_id=? AND kind IN ('task_start','task_finish') ORDER BY seq""",
                (task_id,))]
            for row in rows[:limit] + pinned:
                row["refs"] = [dict(ref) for ref in db.execute("""
                    SELECT r.event_id,r.role,r.ordinal,p.format,p.byte_count
                    FROM payload_refs r JOIN payloads p USING(digest)
                    WHERE r.task_id=? AND r.event_id=? ORDER BY r.role,r.ordinal""",
                    (task_id, row["event_id"]))]
        page = page_result(rows, limit, lambda row: row["seq"])
        task.pop("owner_run")
        return task | {"events": page["items"], "pinned": pinned, "next_cursor": page["next_cursor"]}

    def ranks(self, task_id, search_id, chunk_id, document_id, source_path):
        with self.snapshot() as (db, now, owner):
            self._visible(db, task_id, now, owner)
            search = db.execute("SELECT kind FROM events WHERE task_id=? AND event_id=?", (task_id, search_id)).fetchone()
            if search is None or search["kind"] != "search_start":
                raise ValueError("trace_event_not_found")
            rows = db.execute("""
                SELECT e.event_id,e.kind,e.state,count(c.rank) AS archived_rows,
                    min(CASE WHEN (? IS NULL OR c.chunk_id=?) AND (? IS NULL OR c.document_id=?)
                                  AND (? IS NULL OR c.source_path=?) THEN c.rank END) AS rank
                FROM events e LEFT JOIN candidates c ON c.task_id=e.task_id AND c.stage_event_id=e.event_id
                WHERE e.task_id=? AND e.parent_id=? GROUP BY e.event_id ORDER BY e.seq
                """, (chunk_id, chunk_id, document_id, document_id, source_path, source_path, task_id, search_id))
            stages = {row["kind"]: dict(row) for row in rows if row["kind"] in STAGES}
        return {"items": [stages.get(stage, {"kind": stage, "state": "unrecorded", "rank": None,
                                            "archived_rows": None}) for stage in STAGES]}
