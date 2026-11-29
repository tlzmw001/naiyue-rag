"""Merge approved proposals and construct immutable evaluation versions."""

from collections import defaultdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from ..core.evaluation_boundary import EVALUATION_MARKER, MATERIALS_MARKER
from ..storage.trace_lock import writer_lock
from .curation_review import batch_root, path_id, read_candidate, read_proposal, validate_gold
from .curation_scan import read_json
from .evaluation_dataset import child, jsonl, scenarios, sha, verified, write_rows
from .evaluation_inputs import EvaluationError, digest, read_questions
from .evaluation_report import create_text, write_json


def inventory(root):
    files = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise EvaluationError("curation_unsafe_version_path")
        name = path.relative_to(root).as_posix()
        if path.is_file() and name != "version.json":
            files[name] = sha(path.read_bytes())
        elif not (path.is_dir() or path.is_file()):
            raise EvaluationError("curation_unsafe_version_path")
    return files


def version(root):
    root = root.absolute()
    meta = read_json(child(root, "version.json"))
    if (meta["schema_version"] != 1 or meta["files"] != inventory(root) or
            meta["version_digest"] != digest({k: v for k, v in meta.items() if k != "version_digest"})):
        raise EvaluationError("curation_invalid_version")
    return meta


def version_for_input(path):
    """Return the verified version identity for datasets exported by curation."""
    for root in Path(path).absolute().parents:
        if not (root / "cases.json").is_file() or not (root / "version.json").is_file():
            continue
        version_meta = version(root)
        if Path(path).absolute().relative_to(root).as_posix() not in version_meta["files"]:
            raise EvaluationError("curation_input_not_in_version")
        return version_meta["version_digest"]
    return None


def signature(row):
    return digest({key: row[key] for key in
                   ("kind", "family", "split", "draft", "rubric", "review_materials", "gold", "parent_task_id",
                    "corpus_ref", "attachment_sha256") if key in row})


def merge(batch, previous, baseline=None):
    parent = version(previous) if previous else None
    prior = read_json(child(previous.absolute(), "cases.json")) if previous else []
    cases = {entry["draft"]["id"]: entry for entry in prior}
    counts = dict(added=0, revised=0, linked=0, duplicates=0, retained=len(prior))
    prior_links = read_json(child(previous.absolute(), "links.json")) if previous else []
    links, changed = list(prior_links), set()
    if baseline is not None and not baseline.is_file():
        raise EvaluationError("curation_baseline_unavailable")
    baseline = baseline or Path(__file__).resolve().parents[2] / "examples/knowledge-tasks/v2/scenarios.json"
    known = scenarios(baseline) if baseline.is_file() else {}
    baseline_digest = digest(known) if known else (parent or {}).get("baseline_digest")
    if parent and parent.get("baseline_digest") != baseline_digest:
        raise EvaluationError("curation_baseline_conflict")
    baseline_families = {row["family"]: row["split"] for row in known.values()}
    baseline_ids = sorted(set(known).union(*(row["probe_ids"] for row in known.values())))
    if not known and parent:
        baseline_families = parent["baseline_families"]
        baseline_ids = parent["baseline_ids"]
    for file in sorted(child(batch, "decisions").glob("*.json")):
        decision = read_json(child(batch, f"decisions/{path_id(file.stem)}.json"))
        if decision["decision"] not in {"accept", "link_existing"}:
            continue
        proposal = read_proposal(batch, decision["proposal_id"])
        if decision["revision_digest"] != proposal["revision_digest"]:
            raise EvaluationError("curation_stale_review")
        if decision["decision"] == "link_existing":
            link = dict(target_id=path_id(decision["target"]), proposal_id=proposal["proposal_id"],
                        candidate_id=proposal["candidate_id"], archive_digest=proposal["archive_digest"],
                        revision_digest=proposal["revision_digest"], review=decision)
            if link not in links:
                links.append(link)
                counts["linked"] += 1
            continue
        if not proposal["ready"]:
            raise EvaluationError("curation_missing_material")
        uid = proposal["draft"]["id"]
        old = cases.get(uid)
        change = proposal["change"]
        if change["action"] == "revise":
            if (parent is None or change["parent_version_digest"] != parent["version_digest"] or
                    old is None or change["target_id"] != uid or uid in changed or
                    signature(old) != change["previous_case_digest"] or old["kind"] != proposal["kind"] or
                    old["family"] != proposal["family"] or old["split"] != proposal["split"]):
                raise EvaluationError("curation_revision_conflict")
            counts["revised"] += 1
            counts["retained"] -= 1
        elif old:
            if signature(old) != signature(proposal):
                raise EvaluationError("curation_case_conflict")
            counts["duplicates"] += 1
            continue
        else:
            counts["added"] += 1
        candidate = read_candidate(batch, proposal["candidate_id"])
        if (candidate["source_kind"] != "online" or candidate["gaps"] or
                candidate["archive_digest"] != proposal["archive_digest"] or
                digest(candidate["attachment"]) != proposal["attachment_sha256"]):
            raise EvaluationError("curation_source_changed")
        cases[uid] = proposal | dict(review=decision, source=candidate)
        changed.add(uid)
    if not (cases or links) or any(link["target_id"] not in cases and link["target_id"] not in baseline_ids
                                    for link in links):
        raise EvaluationError("curation_missing_case")
    families = dict(baseline_families)
    for row in cases.values():
        if families.setdefault(row["family"], row["split"]) != row["split"]:
            raise EvaluationError("curation_family_split_conflict")
        if row["draft"]["id"] in baseline_ids:
            raise EvaluationError("curation_case_conflict")
    baseline_identity = dict(baseline_digest=baseline_digest, baseline_ids=baseline_ids,
                             baseline_families=baseline_families)
    return parent, cases, counts, links, baseline_identity


def stage_version(staging, batch, previous, cases, links):
    tasks, rubrics, records = [], [], []
    pools = defaultdict(list)
    corpus_assets = {}
    lineage, stable = [], []
    prior_lineage = {row["id"]: row for row in jsonl(child(previous.absolute(), "lineage.jsonl"))
                     if "id" in row} if previous else {}
    for uid, row in sorted(cases.items()):
        ref = path_id(row["corpus_ref"])
        source = row.get("source")
        directory = child(staging, f"corpora/{ref}")
        manifest_path = child(directory, "corpus.json")
        if ref not in corpus_assets:
            batch_corpus = child(batch, f"corpora/{ref}")
            origin = batch_corpus if source is not None else child(previous.absolute(), f"corpora/{ref}")
            manifest = read_json(child(origin, "corpus.json"))
            if origin != batch_corpus and "document_ids" not in manifest:
                refreshed_path = child(batch_corpus, "corpus.json")
                if refreshed_path.is_file():
                    refreshed = read_json(refreshed_path)
                    if refreshed["sources"] == manifest["sources"] and "document_ids" in refreshed:
                        manifest["document_ids"] = refreshed["document_ids"]
            manifest["attachments"] = {}
            directory.mkdir(parents=True, mode=0o700)
            (directory / MATERIALS_MARKER).touch(mode=0o600)
            for item in manifest["sources"]:
                relative = "knowledge/" + item["source_path"]
                raw = verified(child(origin, relative).read_bytes(), item["source_sha256"])
                target = child(directory, relative)
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                with create_text(target) as stream:
                    stream.write(raw.decode("utf-8"))
            corpus_assets[ref] = (manifest_path, manifest)
        _, manifest = corpus_assets[ref]
        if row["kind"] == "business_task":
            task = row["draft"]
            tasks.append(task)
            rubrics.append(row["rubric"])
            records.append(dict(task_id=uid, source="private_trace", split=row["split"],
                                stage="expansion", probe_ids=[], focus=row["goal"]))
            attachment_ref = task.get("attachment_ref")
            if attachment_ref and attachment_ref not in manifest["attachments"]:
                relative = f"attachments/{path_id(attachment_ref)}.md"
                if source is None:
                    parent = child(previous.absolute(), f"corpora/{ref}")
                    entry = read_json(child(parent, "corpus.json"))["attachments"][attachment_ref]
                    raw = verified(child(parent, entry["path"]).read_bytes(), entry["sha256"])
                else:
                    raw = source["attachment"].encode("utf-8")
                target = child(directory, relative)
                target.parent.mkdir(mode=0o700, exist_ok=True)
                marker = target.parent / EVALUATION_MARKER
                marker.touch(mode=0o600, exist_ok=True)
                with create_text(target) as stream:
                    stream.write(raw.decode("utf-8"))
                manifest["attachments"][attachment_ref] = dict(path=relative, sha256=sha(raw))
        else:
            parent_id = row.get("parent_task_id")
            parent_case = cases.get(parent_id) if parent_id else None
            if parent_case and (parent_case["kind"] != "business_task" or
                    any(parent_case[key] != row[key] for key in ("family", "split", "corpus_ref"))):
                raise EvaluationError("curation_invalid_probe_parent")
            pools[ref, "linked" if parent_case else "standalone"].append(row)
        audit = {key: row[key] for key in ("proposal_id", "candidate_id", "archive_digest", "origin",
                                          "evidence_refs", "derivation", "review", "change")}
        if source:
            audit["source"] = {k: source.get(k) for k in ("snapshot", "upstream_run_id", "upstream_call_id")}
        lineage.append(dict(id=uid, **audit) if source is not None else prior_lineage[uid])
        stable.append({key: value for key, value in row.items() if key not in {"source", "asset_origin"}})
    record_by_id = {row["task_id"]: row for row in records}
    for (ref, group), rows in sorted(pools.items()):
        directory = child(staging, f"probes/{ref}/{group}")
        directory.mkdir(parents=True, mode=0o700)
        write_rows(directory / "questions.jsonl", (row["draft"] for row in rows))
        parsed = read_questions(directory / "questions.jsonl")["questions"]
        _, corpus = corpus_assets[ref]
        snapshots = directory / "source-snapshots"
        snapshots.mkdir(mode=0o700)
        texts = {}
        for source in corpus["sources"]:
            path, fingerprint = source["source_path"], source["source_sha256"]
            raw = verified(child(staging, f"corpora/{ref}/knowledge/" + path).read_bytes(), fingerprint)
            texts[path, fingerprint] = raw.decode("utf-8")
            target = snapshots / (fingerprint + ".md")
            if not target.exists():
                with create_text(target) as stream:
                    stream.write(raw.decode("utf-8"))
        write_json(snapshots / "manifest.json", corpus["sources"])
        for row, question in zip(rows, parsed, strict=True):
            validate_gold(row["gold"], texts, question["request"], corpus.get("document_ids"))
            if row["gold"]["request_sha256"] != question["request_sha256"]:
                raise EvaluationError("curation_request_mismatch")
            if group == "linked":
                record_by_id[row["parent_task_id"]]["probe_ids"].append(question["id"])
        write_rows(directory / "gold.jsonl", (row["gold"] for row in rows))
    for path, manifest in corpus_assets.values():
        write_json(path, manifest)
    write_rows(staging / "tasks.jsonl", tasks)
    write_rows(staging / "rubric.jsonl", rubrics)
    write_rows(staging / "lineage.jsonl", [*lineage, *links])
    write_json(staging / "cases.json", stable)
    write_json(staging / "links.json", links)
    write_json(staging / "scenarios.json", dict(schema_version=1,
        sources={"private_trace": {"task_sets": [{"tasks": "tasks.jsonl"}],
                 "questions_template": "probes/{corpus_ref}/linked/questions.jsonl"}}, scenarios=records))
    if len(scenarios(staging / "scenarios.json")) != len(tasks):
        raise EvaluationError("curation_invalid_version")


def export(args):
    batch = batch_root(args.batch)
    target = args.output.absolute()
    workspace_versions = batch.parent.parent / "versions" if batch.parent.name == "batches" else None
    within_workspace = target.is_relative_to(batch.parent) or (
        workspace_versions is not None and target.is_relative_to(workspace_versions)
        and target != workspace_versions)
    if (target.resolve() != target or target.is_relative_to(batch) or batch.is_relative_to(target)
            or not within_workspace
            or any((parent / "version.json").is_file() and (parent / "cases.json").is_file()
                   for parent in target.parents)):
        raise EvaluationError("curation_invalid_output")
    with writer_lock(batch / ".batch.lock"):
        source = read_json(child(batch, "manifest.json"))
        for value in source["protected_roots"]:
            root = Path(value)
            if target.is_relative_to(root) or root.is_relative_to(target):
                raise EvaluationError("curation_invalid_output")
        parent, cases, counts, links, baseline = merge(batch, args.previous, getattr(args, "baseline", None))
        target.parent.mkdir(parents=True, exist_ok=True)
        with writer_lock(target.parent / f".{target.name}.curation.lock"):
            with TemporaryDirectory(dir=target.parent) as tmp:
                staging = Path(tmp) / "version"
                staging.mkdir(mode=0o700)
                (staging / EVALUATION_MARKER).touch(mode=0o600)
                stage_version(staging, batch, args.previous, cases, links)
                meta = dict(schema_version=1, version=target.name,
                            parent=parent["version_digest"] if parent else None, files=inventory(staging),
                            counts=counts, **baseline)
                write_json(staging / "version.json", meta | {"version_digest": digest(meta)})
                if target.exists():
                    if version(target)["version_digest"] != digest(meta):
                        raise EvaluationError("curation_version_conflict")
                else:
                    staging.rename(target)
    print(json.dumps({"version": str(target), **counts}))
    return 0
