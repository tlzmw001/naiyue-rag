"""Export a self-contained, operator-selected replay for review."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..storage.trace_lock import writer_lock
from ..storage.trace_store import digest_for, json_text


def export_task(reader, task_id, destination, *, diagnostic=False):
    destination = Path(destination).absolute()
    if destination.resolve() != destination or not destination.parent.is_dir():
        raise ValueError("trace_export_unsafe_path")
    guard = destination.with_name("." + destination.name + ".trace-export.lock")
    with writer_lock(guard), TemporaryDirectory(dir=destination.parent, prefix=".trace-export-") as work:
        if destination.exists():
            raise ValueError("trace_export_exists")
        staging = Path(work) / "archive"
        payload_dir = staging / "payloads"
        payload_dir.mkdir(mode=0o700, parents=True)
        manifest = {"schema_version": 1, "task_id": task_id, "payloads": {}}
        with reader.snapshot() as (db, now, owner):
            task = reader._task(db, task_id, now, owner)
            if task["run_status"] == "running":
                raise ValueError("trace_busy")
            if task["archive_status"] != "complete" and not diagnostic:
                raise ValueError("trace_partial_requires_diagnostic")
            manifest["kind"] = "diagnostic" if diagnostic else "pending_review"
            for event in task["events"]:
                rows = db.execute("""SELECT * FROM candidates WHERE task_id=? AND stage_event_id=?
                    ORDER BY rank""", (task_id, event["event_id"]))
                event["candidates"] = [dict(row) for row in rows]
                for row in event["candidates"]:
                    row["location"] = json.loads(row.pop("location_json"))
                    row["scores"] = json.loads(row.pop("scores_json"))
                for ref in event["refs"]:
                    key = ref["digest"]
                    if key in manifest["payloads"]:
                        continue
                    body = reader._payload(db, task_id, ref)
                    relative = f"payloads/{key}"
                    saved = staging / relative
                    saved.write_bytes(body)
                    if digest_for(ref["format"], saved.read_bytes()) != key:
                        raise ValueError("trace_export_verify_failed")
                    manifest["payloads"][key] = dict(path=relative, format=ref["format"],
                                                     byte_count=len(body))
        task_bytes = json_text(task).encode()
        (staging / "task.json").write_bytes(task_bytes)
        manifest["task_digest"] = digest_for("json", task_bytes)
        (staging / "manifest.json").write_text(json_text(manifest), encoding="utf-8")
        if destination.exists():
            raise ValueError("trace_export_exists")
        staging.rename(destination)
    return manifest
