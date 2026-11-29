"""Read archived tasks and freeze the inputs needed by offline curation."""

from datetime import datetime, timezone
import json
import logging
import sqlite3
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from ..core.evaluation_boundary import MATERIALS_MARKER
from ..core.errors import StorageError
from ..storage.trace_lock import writer_lock
from ..storage.trace_store import TraceReader, digest_for
from .evaluation_dataset import child, new_output, sha, verified
from .evaluation_inputs import EvaluationError, digest
from .evaluation_report import create_text, write_json
from .evaluation_stages import manifest_for, open_bundle
from .trace_export import export_task

LOGGER = logging.getLogger(__name__)

HEX = re.compile(r"[0-9a-f]{64}")
IDENTITY = re.compile(r"[A-Za-z0-9_-]{1,64}")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def timestamp(value):
    dt = datetime.fromisoformat(value)
    if dt.utcoffset() is None:
        raise EvaluationError("curation_invalid_window")
    delta = dt - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds


def protected_roots(settings):
    return [str(Path(root).resolve()) for root in (settings.knowledge_base_root, settings.data_root,
                                                 settings.storage.storage_root, settings.sparse.cache_dir)]


def check_destination(output, settings):
    path = Path(output).absolute()
    if path != path.resolve():
        raise EvaluationError("curation_invalid_output")
    for value in protected_roots(settings):
        root = Path(value)
        if path.is_relative_to(root) or root.is_relative_to(path):
            raise EvaluationError("curation_invalid_output")
    return path


def select(reader, args):
    if args.task_id:
        if any(value is not None for value in (args.start, args.end, args.seed, args.normal, args.interesting)):
            raise EvaluationError("curation_invalid_selection")
        return sorted(set(args.task_id)), {}
    if not args.start or not args.end or not args.seed:
        raise EvaluationError("curation_invalid_window")
    start, stop = timestamp(args.start), timestamp(args.end)
    quotas = {"normal": args.normal if args.normal is not None else 3,
              "interesting": args.interesting if args.interesting is not None else 3}
    if start >= stop or min(quotas.values()) < 0:
        raise EvaluationError("curation_invalid_window")
    pools = {"normal": [], "interesting": [], "unknown": []}
    cursor = (stop, "")
    finished = False
    while not finished:
        page = reader.list_tasks(cursor, 100)
        for row in page["items"]:
            if row["created_us"] < start:
                finished = True
                break
            try:
                task = reader.read_task(row["task_id"])
            except ValueError:
                pools["unknown"].append(row["task_id"])
                continue
            if task["archive_status"] != "complete":
                pool = "unknown"
            else:
                interesting = (task["run_status"] != "completed" or
                               sum(e["kind"] == "search_start" for e in task["events"]) > 1 or
                               any(e["kind"] == "tool_result" and e["state"] != "ok" for e in task["events"]))
                pool = "interesting" if interesting else "normal"
            pools[pool].append(row["task_id"])
        cursor = page["next_cursor"]
        finished = finished or cursor is None
    selected = [uid for pool, quota in quotas.items()
                for uid in sorted(pools[pool], key=lambda uid: (digest([args.seed, uid]), uid))[:quota]]
    return selected, {pool: {"population": len(ids), "selected": len(set(selected) & set(ids))}
                      for pool, ids in pools.items()}


def load_export(directory, task_id):
    directory = directory.absolute()
    manifest = read_json(child(directory, "manifest.json"))
    raw = child(directory, "task.json").read_bytes()
    if (manifest["schema_version"] != 1 or manifest["task_id"] != task_id or
            digest_for("json", raw) != manifest["task_digest"]):
        raise EvaluationError("curation_corrupt_export")
    task = json.loads(raw)
    if (task["task_id"] != task_id or task["run_status"] == "running" or
            manifest["kind"] not in ({"pending_review", "diagnostic"} if task["archive_status"] == "complete" else {"diagnostic"})):
        raise EvaluationError("curation_corrupt_export")
    values, claimed = {}, set()
    for event in task["events"]:
        for ref in event["refs"]:
            fingerprint = ref["digest"]
            key = (event["event_id"], ref["role"], ref["ordinal"])
            if (not HEX.fullmatch(fingerprint) or key in values or ref["event_id"] != key[0] or
                    type(key[2]) is not int or key[2] < 1):
                raise EvaluationError("curation_corrupt_export")
            entry = manifest["payloads"][fingerprint]
            if entry["path"] != f"payloads/{fingerprint}":
                raise EvaluationError("curation_corrupt_export")
            body = child(directory, entry["path"]).read_bytes()
            if (entry["format"] != ref["format"] or entry["byte_count"] != ref["byte_count"] or
                    len(body) != ref["byte_count"] or digest_for(ref["format"], body) != fingerprint):
                raise EvaluationError("curation_corrupt_export")
            values[key] = json.loads(body) if ref["format"] == "json" else body.decode("utf-8")
            claimed.add(fingerprint)
    if claimed != manifest["payloads"].keys():
        raise EvaluationError("curation_corrupt_export")
    return task, values, manifest["task_digest"]


def freeze_corpus(batch, settings, snapshot):
    bundle_id = snapshot["bundle_id"]
    if not isinstance(bundle_id, str) or not HEX.fullmatch(bundle_id):
        raise EvaluationError("curation_missing_corpus")
    directory = child(batch, f"corpora/{bundle_id}")
    if directory.exists():
        manifest = read_json(child(directory, "corpus.json"))
        for source in manifest["sources"]:
            verified(child(directory, "knowledge/" + source["source_path"]).read_bytes(), source["source_sha256"])
        if "document_ids" not in manifest:
            bundle = open_bundle(settings, bundle_id)
            if manifest["sources"] != manifest_for(bundle):
                raise EvaluationError("curation_source_changed")
            manifest["document_ids"] = {doc.metadata["source_path"]: doc.id for doc in bundle.documents}
            write_json(child(directory, "corpus.json"), manifest)
        return bundle_id
    bundle = open_bundle(settings, bundle_id)
    sources = manifest_for(bundle)
    directory.parent.mkdir(exist_ok=True, mode=0o700)
    with TemporaryDirectory(dir=directory.parent) as temporary:
        staging = Path(temporary) / "corpus"
        staging.mkdir(mode=0o700)
        (staging / MATERIALS_MARKER).touch(mode=0o600)
        for doc in bundle.documents:
            target = child(staging, "knowledge/" + doc.metadata["source_path"])
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            raw = verified(doc.text.encode("utf-8"), doc.metadata["source_sha256"])
            with create_text(target) as stream:
                stream.write(raw.decode("utf-8"))
        write_json(staging / "corpus.json", dict(schema_version=1, corpus_ref=bundle_id,
                                                sources=sources, attachments={},
                                                document_ids={doc.metadata["source_path"]: doc.id
                                                              for doc in bundle.documents}))
        staging.rename(directory)
    return bundle_id


def candidate(batch, settings, task_id, archive, source_kind, expected_digest=None):
    task, values, archive_digest = load_export(archive, task_id)
    if expected_digest is not None and expected_digest != archive_digest:
        raise EvaluationError("curation_corrupt_export")
    question = values.get(("root", "question", 1))
    attachment = values.get(("root", "attachment", 1))
    request = values.get(("root", "request", 1), {})
    snapshots = [value for (_, role, _), value in values.items() if role == "snapshot"]
    searches = {e["event_id"]: values.get((e["event_id"], "stage_output", 1))
                for e in task["events"] if e["kind"] == "search_start"}
    gaps = []
    if not question or attachment is None:
        gaps.append("curation_missing_input")
    if task["archive_status"] != "complete":
        gaps.append("curation_partial_archive")
    if source_kind != "online":
        gaps.append("curation_non_online_source")
    corpus = None
    try:
        corpus = freeze_corpus(batch, settings, snapshots[0]) if snapshots else None
    except (EvaluationError, StorageError):
        corpus = None
    if corpus is None:
        gaps.append("curation_missing_corpus")
    evidence = []
    for event in task["events"]:
        eid = event["event_id"]
        for ref in event["refs"]:
            role, ordinal = ref["role"], ref["ordinal"]
            if role in {"request", "configuration"}:
                continue
            evidence.append(dict(id=f"E{len(evidence) + 1}", event_id=eid, role=role, ordinal=ordinal))
    return dict(schema_version=1, task_id=task_id, source_kind=source_kind, archive_digest=archive_digest,
                run_status=task["run_status"], archive_status=task["archive_status"], question=question,
                attachment=attachment, request=request, snapshot=snapshots[0] if snapshots else None,
                searches=searches, evidence=evidence, gaps=gaps, corpus_ref=corpus,
                upstream_run_id=task.get("upstream_run_id"), upstream_call_id=task.get("upstream_call_id"))


def scan(args, settings):
    output = check_destination(args.output, settings)
    database = settings.trace.path_at(settings.data_root)
    reader = TraceReader(database)
    source_id = sha(str(database.resolve()).encode())
    incoming_digest = None
    source_kind = "unknown" if args.archive else "online"
    if args.resume:
        if any((args.task_id, args.archive, args.start, args.end, args.seed)) or any(
                value is not None for value in (args.normal, args.interesting)):
            raise EvaluationError("curation_invalid_selection")
    else:
        if args.archive:
            if not args.task_id or len(args.task_id) != 1:
                raise EvaluationError("curation_invalid_selection")
            if len(args.task_id) == 1 and not IDENTITY.fullmatch(args.task_id[0]):
                raise EvaluationError("curation_invalid_task")
            _, _, incoming_digest = load_export(args.archive, args.task_id[0])
            if database.is_file():
                with TemporaryDirectory() as tmp:
                    reference = Path(tmp).resolve() / "trace"
                    try:
                        original = export_task(reader, args.task_id[0], reference, diagnostic=True)
                    except ValueError as error:
                        if str(error) not in {"trace_busy", "trace_task_not_found", "trace_recovery_required"}:
                            raise
                    else:
                        if original["task_digest"] == incoming_digest:
                            source_kind = "online"
        elif not database.is_file():
            raise EvaluationError("trace_archive_not_found")
        selected, pools = select(reader, args)
        if any(not IDENTITY.fullmatch(uid) for uid in selected):
            raise EvaluationError("curation_invalid_task")
        output.parent.mkdir(parents=True, exist_ok=True)
        with writer_lock(output.parent / f".{output.name}.curation.lock"):
            if output.exists():
                raise EvaluationError("evaluation_output_exists")
            with TemporaryDirectory(dir=output.parent) as temporary:
                staging = new_output(Path(temporary).resolve() / "batch")
                write_json(staging / "manifest.json", dict(
                    schema_version=1, source_id=source_id, source_kind=source_kind,
                    protected_roots=protected_roots(settings), selected=selected, seed=args.seed,
                    start=args.start, end=args.end, pools=pools,
                    archive=str(args.archive.resolve()) if args.archive else None,
                    archive_digest=incoming_digest, results={}))
                staging.rename(output)
    with writer_lock(output / ".batch.lock"):
        manifest = read_json(child(output, "manifest.json"))
        if manifest["source_id"] != source_id:
            raise EvaluationError("curation_source_mismatch")
        for uid in manifest["selected"]:
            previous = manifest["results"].get(uid, {})
            if previous.get("status") == "diagnostic":
                continue
            archive = child(output, f"archives/{uid}")
            archive.parent.mkdir(exist_ok=True, mode=0o700)
            destination = child(output, f"candidates/{uid}.json")
            destination.parent.mkdir(exist_ok=True, mode=0o700)
            try:
                if not IDENTITY.fullmatch(uid):
                    raise EvaluationError("curation_invalid_task")
                expected_digest = manifest.get("archive_digest") or previous.get("archive_digest")
                if manifest["archive"] and not expected_digest:
                    raise EvaluationError("curation_unverified_archive")
                if previous.get("status") == "ready":
                    # Older batches can recover document IDs from the original published bundle.
                    saved = read_json(destination)
                    corpus = read_json(child(output, f"corpora/{saved['corpus_ref']}/corpus.json"))
                    if "document_ids" in corpus:
                        continue
                if not archive.exists():
                    if manifest["archive"]:
                        with TemporaryDirectory(dir=archive.parent) as tmp:
                            source = Path(manifest["archive"])
                            incoming = read_json(child(source, "manifest.json"))
                            if load_export(source, uid)[2] != expected_digest:
                                raise EvaluationError("curation_corrupt_export")
                            staging = Path(tmp) / "archive"
                            (staging / "payloads").mkdir(parents=True, mode=0o700)
                            for relative in ("manifest.json", "task.json",
                                             *(entry["path"] for entry in incoming["payloads"].values())):
                                raw = child(source, relative).read_bytes()
                                with create_text(child(staging, relative)) as stream:
                                    stream.write(raw.decode("utf-8"))
                            if load_export(staging, uid)[2] != expected_digest:
                                raise EvaluationError("curation_corrupt_export")
                            staging.rename(archive)
                    else:
                        export_task(reader, uid, archive, diagnostic=True)
                record = candidate(output, settings, uid, archive, manifest["source_kind"], expected_digest)
                write_json(destination, record)
                status = "diagnostic" if record["source_kind"] != "online" else (
                    "needs_material" if record["gaps"] else "ready")
                result = dict(status=status, gaps=record["gaps"], archive_digest=record["archive_digest"])
            except (EvaluationError, OSError, ValueError, KeyError, TypeError, sqlite3.Error) as error:
                code = getattr(error, "code", None) or str(error)
                status = {"trace_busy": "pending", "trace_task_not_found": "expired"}.get(code, "failed")
                result = dict(status=status, error=code if re.fullmatch(r"[a-z_]+", code) else "curation_read_failed")
                if previous.get("archive_digest"):
                    result["archive_digest"] = previous["archive_digest"]
                LOGGER.warning("curation_task_unavailable task_id=%s code=%s", uid, result["error"])
            manifest["results"][uid] = result
            write_json(output / "manifest.json", manifest)
    print(json.dumps({"batch": str(output), "selected": len(manifest["selected"]), "results": manifest["results"]}))
    return 2 if any(item["status"] not in {"ready", "diagnostic"} for item in manifest["results"].values()) else 0
