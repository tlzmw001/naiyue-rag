"""Freeze source intervals and score saved retrieval runs without model calls."""

from collections import defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import mean

from .evaluation_dataset import child, jsonl, new_output, sha, verified, write_rows
from .evaluation_inputs import EvaluationError, digest
from .evaluation_report import create_text, write_json
from .evaluation_stages import manifest_for, open_bundle

STAGES = ("dense", "sparse", "fusion", "rerank", "final")


def read_run(root):
    root = Path(root)
    meta = json.loads((root / "run.json").read_text(encoding="utf-8"))
    rows = jsonl(root / "results.jsonl")
    planned = [(q["id"], q["request_sha256"]) for q in meta["questions"]]
    observed = [(q["id"], q["request_sha256"]) for q in rows]
    if (meta["status"] not in ("completed", "partial") or planned != observed or
            len(set(q[0] for q in planned)) != len(planned) or meta["remaining_ids"]):
        raise EvaluationError("evaluation_incomplete_run")
    observed_stages = root / "stages.jsonl"
    sidecars = jsonl(observed_stages) if observed_stages.exists() else []
    if (len({s["id"] for s in sidecars}) != len(sidecars) or
            any((s["id"], s["request_sha256"]) not in planned for s in sidecars)):
        raise EvaluationError("evaluation_invalid_stages")
    successful = {row["id"]: row["result"] for row in rows if row["status"] == "success"}
    for side in sidecars:
        observed = successful.get(side["id"])
        if observed is None:
            raise EvaluationError("evaluation_invalid_stages")
        trace_id = observed.get("observations", {}).get("retrieval", {}).get("trace_id")
        if side.get("trace_id") != trace_id:
            raise EvaluationError("evaluation_invalid_stages")
    return meta, rows, {s["id"]: s for s in sidecars}


def interval(item, span):
    return (item["source_path"], item["source_sha256"], span["start_char"], span["end_char"])


def validate_range(value, sources, quote=None):
    path, fingerprint, start, end = value
    text = sources.get((path, fingerprint))
    if (text is None or type(start) is not int or type(end) is not int or
            not 0 <= start < end <= len(text) or (quote is not None and quote != text[start:end])):
        raise EvaluationError("evaluation_source_span_mismatch")
    return value


def evidence_spans(item, sources):
    body = validate_range(interval(item, item["body_span"]), sources, item["body"])
    contexts = [validate_range(interval(item, ctx["span"]), sources, ctx["text"])
                for ctx in item.get("contexts", [])]
    return [body, *contexts]


def source_snapshots(directory, manifest):
    sources = {}
    for item in manifest:
        fingerprint = item["source_sha256"]
        raw = child(directory.resolve(), fingerprint + ".md").read_bytes()
        sources[item["source_path"], fingerprint] = verified(raw, fingerprint).decode("utf-8")
    return sources


def stage_items(row, side, stage, sources):
    if stage == "final":
        items = [evidence_spans(item, sources) for item in row["result"]["evidence"]]
        if side.get("final") is not None and side["final"] != [e["chunk_id"] for e in row["result"]["evidence"]]:
            raise EvaluationError("evaluation_invalid_stages")
        return items
    ids = side.get(stage)
    if ids is None:
        return None
    return [[validate_range(interval(side["sources"][uid], side["sources"][uid]["span"]), sources)]
            for uid in ids]


def evidence(settings, runs, output):
    loaded = [read_run(path) for path in runs]
    first, _, _ = loaded[0]
    manifest = first["source_manifest"]
    if any(meta["source_manifest"] != manifest or meta["questions"] != first["questions"]
           for meta, _, _ in loaded):
        raise EvaluationError("evaluation_comparison_mismatch")
    bundle = open_bundle(settings, first["active"]["version"]["bundle_id"])
    if manifest_for(bundle) != manifest:
        raise EvaluationError("evaluation_corpus_mismatch")
    sources = {(doc.metadata["source_path"], doc.metadata["source_sha256"]): doc.text
               for doc in bundle.documents}
    candidates = {}
    for meta, rows, sidecars in loaded:
        run_id = meta.get("run_id") or digest(meta)
        for row in rows:
            if row["status"] != "success":
                continue
            for stage in STAGES:
                positions = stage_items(row, sidecars.get(row["id"], {}), stage, sources)
                for rank, parts in enumerate(positions or [], 1):
                    identity = digest(parts)
                    item = candidates.setdefault((row["id"], identity), dict(
                        id=row["id"], candidate_id=identity, occurrences=[], spans=[
                            dict(source_path=p, source_sha256=h, start_char=s, end_char=e,
                                 quote=sources[p, h][s:e]) for p, h, s, e in parts]))
                    item["occurrences"].append(dict(run_id=run_id,
                                                    stage=stage, rank=rank))
    from .evaluation_run import _output_directory
    path = _output_directory(output, settings)
    snapshots = path / "source-snapshots"
    snapshots.mkdir(mode=0o700)
    for (_, fingerprint), body in sources.items():
        raw = verified(body.encode("utf-8"), fingerprint)
        target = snapshots / (fingerprint + ".md")
        if not target.exists():
            with create_text(target) as stream:
                stream.write(raw.decode("utf-8"))
    write_json(snapshots / "manifest.json", manifest)
    write_rows(path / "candidates.jsonl", candidates.values())
    write_rows(path / "gold.jsonl", (dict(q, schema_version=1, review_status="pending",
                                          answerable=None, required_units=[])
                                    for q in first["questions"]))
    return 0


def covered(parts, units):
    ranges = defaultdict(list)
    for path, fingerprint, start, end in parts:
        ranges[path, fingerprint].append((start, end))

    def complete(alternative):
        path, fingerprint, start, end = alternative
        for left, right in sorted(ranges[path, fingerprint]):
            if left > start:
                break
            start = max(start, right)
            if start >= end:
                return True
        return False

    return [i for i, alternatives in enumerate(units) if any(map(complete, alternatives))]


def measure(positions, units, k, grades=None, pool=None):
    prefix = positions[:k]
    hits = covered([span for item in prefix for span in item], units)
    rank = next((i for i in range(1, len(prefix) + 1)
                 if covered([span for item in prefix[:i] for span in item], units)), None)
    result = dict(hit=int(bool(hits)), recall=len(hits) / len(units),
                  complete=int(len(hits) == len(units)), rr=1 / rank if rank else 0,
                  covered=hits, returned=len(prefix), precision=None, returned_precision=None, ndcg=None)
    if grades is not None:
        direct = grades[:k].count(2)
        result.update(precision=direct / k, returned_precision=direct / len(prefix) if prefix else None)
        if pool is not None:
            def dcg(values):
                return sum((2 ** grade - 1) / math.log2(i + 2) for i, grade in enumerate(values[:k]))
            ideal = dcg(sorted(pool, reverse=True))
            result["ndcg"] = dcg(grades) / ideal if ideal else None
    return result


def gold_units(row, sources):
    units = {}
    for unit in row["required_units"]:
        uid = unit["unit_id"]
        if uid in units or not unit["alternatives"]:
            raise EvaluationError("evaluation_invalid_gold")
        units[uid] = [validate_range(interval(alt, alt), sources, alt["quote"]) for alt in unit["alternatives"]]
    if row["answerable"] is True and not units:
        raise EvaluationError("evaluation_invalid_gold")
    return units


def score(run, gold, ks, output):
    meta, rows, sidecars = read_run(run)
    gold = Path(gold)
    from .curation_publish import version_for_input
    gold_version = version_for_input(gold)
    if gold_version and meta.get("dataset_version_digest") != gold_version:
        raise EvaluationError("curation_score_version_mismatch")
    snapshots = gold.parent / "source-snapshots"
    manifest = json.loads((snapshots / "manifest.json").read_text(encoding="utf-8"))
    if manifest != meta["source_manifest"]:
        raise EvaluationError("evaluation_corpus_mismatch")
    sources = source_snapshots(snapshots, manifest)
    gold_rows = jsonl(gold)
    labels = {row["id"]: row for row in gold_rows}
    questions = {row["id"]: row["request_sha256"] for row in rows}
    if (len(labels) != len(gold_rows) or any(row["schema_version"] != 1
            or questions.get(row["id"]) != row["request_sha256"]
            or row["review_status"] not in ("reviewed", "pending")
            or (row["review_status"] == "reviewed" and type(row["answerable"]) is not bool)
            or (row["review_status"] == "pending" and row["answerable"] is not None)
            for row in gold_rows)):
        raise EvaluationError("evaluation_invalid_gold")
    depths = meta.get("depths", {"final": meta["rank_limit"]})
    if any(k <= 0 or not any(depth and depth >= k for depth in depths.values()) for k in ks):
        raise EvaluationError("evaluation_invalid_k")
    qrels_file = gold.parent / "qrels.jsonl"
    qrels = defaultdict(dict)
    pool = defaultdict(set)
    if qrels_file.exists():
        for item in jsonl(gold.parent / "candidates.jsonl"):
            parts = [validate_range(interval(part, part), sources, part["quote"]) for part in item["spans"]]
            uid, identity = item["id"], item["candidate_id"]
            if uid not in questions or identity != digest(parts) or identity in pool[uid]:
                raise EvaluationError("evaluation_invalid_qrels")
            pool[uid].add(identity)
        for row in jsonl(qrels_file):
            labels_for_probe = qrels[row["id"]]
            candidate, grade = row["candidate_id"], row["grade"]
            if (candidate not in pool[row["id"]] or candidate in labels_for_probe or
                    type(grade) is not int or grade not in (0, 1, 2)):
                raise EvaluationError("evaluation_invalid_qrels")
            labels_for_probe[candidate] = grade
    checks_file = gold.parent / "index-checks.jsonl"
    checks = {(row["probe_id"], row["unit_id"]): row["expect_single_block"]
              for row in jsonl(checks_file)} if checks_file.exists() else {}
    index_file = Path(run) / "index-spans.jsonl"
    blocks = [evidence_spans(item, sources) for item in jsonl(index_file)] if index_file.exists() else []
    whole_index = [span for block in blocks for span in block]
    details, summaries, index_checks, changes = [], defaultdict(list), [], []
    for row in rows:
        uid = row["id"]
        card = labels.get(uid)
        if not card or card["review_status"] != "reviewed" or not card["answerable"]:
            state = "missing" if card is None else "unanswerable" if card["review_status"] == "reviewed" else "pending"
            details.append(dict(id=uid, state=state))
            continue
        gold_map = gold_units(card, sources)
        units = list(gold_map.values())
        if blocks:
            for unit_id, alternatives in gold_map.items():
                index_checks.append(dict(id=uid, unit_id=unit_id,
                    available=bool(covered(whole_index, [alternatives])),
                    single_block=any(covered(block, [alternatives]) for block in blocks)
                        if checks.get((uid, unit_id)) else None))
        side = sidecars.get(uid, {})
        positions_by_stage = {}
        for stage in STAGES:
            positions = (stage_items(row, side, stage, sources) if row["status"] == "success"
                         else [] if stage == "final" else None)
            positions_by_stage[stage] = positions
            for k in sorted(set(ks)):
                if positions is None or (depths.get(stage) or 0) < k:
                    state = "skipped" if stage == "rerank" and stage in side and side[stage] is None else "unobserved"
                    details.append(dict(id=uid, stage=stage, k=k, state=state))
                    continue
                grades = [qrels[uid].get(digest(parts)) for parts in positions[:k]]
                complete_grades = bool(qrels[uid]) and None not in grades
                metrics = measure(positions, units, k, grades if complete_grades else None,
                                  list(qrels[uid].values())
                                  if complete_grades and pool[uid] == qrels[uid].keys() else None)
                metrics["covered"] = [list(gold_map)[i] for i in metrics["covered"]]
                first_rank = {}
                for position in range(1, min(k, len(positions)) + 1):
                    prefix = [span for parts in positions[:position] for span in parts]
                    for index in covered(prefix, units):
                        first_rank.setdefault(list(gold_map)[index], position)
                repeated = len(positions[:k]) - len({digest(item) for item in positions[:k]})
                details.append(dict(id=uid, stage=stage, k=k,
                                    state=row["status"], first_rank=first_rank, repeated=repeated, **metrics))
                summaries[stage, k].append(metrics)
        dense, sparse = positions_by_stage["dense"], positions_by_stage["sparse"]
        if dense is not None and sparse is not None:
            found = covered([span for parts in dense + sparse for span in parts], units)
            details.append(dict(id=uid, stage="union", state="success",
                covered=[list(gold_map)[i] for i in found], recall=len(found) / len(units),
                dense_depth=len(dense), sparse_depth=len(sparse)))
        for k in sorted(set(ks)):
            sequence = [item for item in details if item["id"] == uid and item.get("k") == k
                        and item["stage"] in ("fusion", "rerank", "final") and "covered" in item]
            if dense is not None and sparse is not None:
                found = covered([span for parts in dense + sparse for span in parts], units)
                if sequence:
                    sequence.insert(0, dict(stage="union_full", covered=[list(gold_map)[i] for i in found]))
            for earlier, later in zip(sequence, sequence[1:]):
                before, after = set(earlier["covered"]), set(later["covered"])
                changes.append(dict(id=uid, k=k, before=earlier["stage"], after=later["stage"],
                                    lost=sorted(before - after), gained=sorted(after - before)))
    aggregate = []
    for (stage, k), values in summaries.items():
        stats = {}
        for name in ("hit", "recall", "complete", "rr", "precision", "ndcg", "returned_precision"):
            subset = [value[name] for value in values if value[name] is not None]
            stats["mrr" if name == "rr" else name] = dict(n=len(subset), mean=mean(subset) if subset else None)
        aggregate.append(dict(stage=stage, k=k, metrics=stats))
    index_summary = {}
    if index_file.exists():
        eligible = [row for row in index_checks if row["single_block"] is not None]
        index_summary = dict(documents=dict(verified=len(sources), expected=len(manifest)),
            units=dict(covered=sum(row["available"] for row in index_checks), total=len(index_checks)),
            single_block=dict(covered=sum(row["single_block"] for row in eligible), total=len(eligible)))
    path = new_output(output)
    write_json(path / "score.json", dict(run_id=meta.get("run_id") or digest(meta), corpus_ref=meta.get("corpus_ref"),
        active=meta.get("active"), configuration=meta.get("configuration"),
        dataset_version_digest=meta.get("dataset_version_digest"),
        source_manifest=manifest, sources_sha256=digest(manifest), gold_sha256=sha(gold.read_bytes()),
        qrels_sha256=sha(qrels_file.read_bytes()) if qrels_file.exists() else None,
        questions_sha256=meta["questions_sha256"], probe_request_sha256=questions, failed=meta["failed"],
        summary=aggregate, index_summary=index_summary, index_checks=index_checks, stage_changes=changes, rows=details))
    with create_text(path / "score.md") as stream:
        stream.write("# 检索评分\n\n" + "\n".join(
            f"- {a['stage']} @{a['k']} Recall {a['metrics']['recall']['mean']} (n={a['metrics']['recall']['n']})"
            for a in aggregate) + "\n")
    fields = ("id", "stage", "k", "state", "recall", "hit", "complete", "rr", "precision", "ndcg")
    from .evaluation_report import _cell
    with create_text(path / "per-question.csv") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows([_cell(row.get(key, "")) for key in fields] for row in details)
    return 0
