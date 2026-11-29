"""Prepare blinded human review sheets and summarize scored pairs."""

from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import secrets

from .evaluation_dataset import jsonl, new_output, sha, write_rows
from .evaluation_inputs import EvaluationError
from .evaluation_report import create_text, write_json
from .evaluation_trajectory import observed_excerpt_rounds, route_metrics


def _load(path, file):
    return json.loads((Path(path) / file).read_text(encoding="utf-8"))


def prepare_review(runs, rubric, output):
    from .curation_publish import version_for_input
    rubric_version = version_for_input(rubric)
    cards = jsonl(rubric)
    by_task = {card["id"]: card for card in cards}
    if len(by_task) != len(cards):
        raise EvaluationError("evaluation_duplicate_rubric")
    blind, ratings, mapping, records, rubrics = [], [], {}, [], {}
    for path in runs:
        pair = _load(path, "pair.json")
        if pair["status"] not in ("completed", "partial", "seed_failed"):
            raise EvaluationError("evaluation_incomplete_run")
        if pair.get("dataset_version_digest") != rubric_version:
            raise EvaluationError("curation_rubric_version_mismatch")
        card = by_task.get(pair["task_id"])
        if card is None:
            raise EvaluationError("evaluation_missing_rubric")
        records.append(pair["run_id"])
        rubrics[card["id"]] = card
        if pair["status"] == "seed_failed":
            continue
        seed = _load(path, "seed.json")
        observations = jsonl(Path(path) / "observations.jsonl")
        for arm in ("single", "multi"):
            result = _load(path, arm + ".json")
            if result["run_status"] != "completed":
                continue
            code = secrets.token_hex(12)
            mapping[code] = dict(run_id=pair["run_id"], arm=arm, task_id=card["id"])
            blind.append(dict(blind_id=code, task_id=card["id"], question=seed["question"],
                              attachment=seed["attachment"], answer=result["answer"], rubric=card))
            first = [dict(source="seed", **item) for item in seed["evidence"]["evidence"]]
            visible = {tuple(identity) for row in observations if row["kind"] == "model_input"
                       for identity in row["tools"]} if arm == "multi" else set()
            projection = [row["projection"] for row in observations
                          if row["kind"] == "tool" and tuple(row["identity"]) in visible]
            ratings.extend(dict(blind_id=code, task_id=card["id"], kind="unit", unit_id=unit["id"],
                                verdict="pending", rationale="", answer_quote="", source_ref="")
                           for unit in card["units"])
            ratings.append(dict(blind_id=code, task_id=card["id"], kind="quality", unit_id=None,
                critical_error=None, answer_relevance=None, supported=None, contradicted=None,
                unsupported=None, unobservable=None, context_direct=None, context_background=None,
                context_irrelevant=None, context_unobservable=None, rationale=""))
            yield_row = dict(blind_id=code, question=seed["question"], attachment=seed["attachment"],
                             answer=result["answer"], evidence=first + projection)
            blind[-1]["faithfulness"] = yield_row
    if len(records) != len(set(records)):
        raise EvaluationError("evaluation_duplicate_run")
    path = new_output(output)
    secrets.SystemRandom().shuffle(blind)
    write_rows(path / "blind.jsonl", ({k: v for k, v in row.items() if k != "faithfulness"} for row in blind))
    write_rows(path / "faithfulness.jsonl", (row["faithfulness"] for row in blind))
    order = {row["blind_id"]: i for i, row in enumerate(blind)}
    write_rows(path / "ratings.jsonl", sorted(ratings, key=lambda row: order[row["blind_id"]]))
    write_json(path / "mapping.json", dict(runs=records, answers=mapping, rubrics=rubrics, rubric_sha256=sha(Path(rubric).read_bytes()),
        units={uid: [unit["id"] for unit in by_task[uid]["units"]] for uid in {r["task_id"] for r in mapping.values()}}))
    return 0


def verdict(rows):
    units = [row for row in rows if row["kind"] == "unit"]
    quality = next(row for row in rows if row["kind"] == "quality")
    states = {row["unit_id"]: row["verdict"] for row in units}
    correct = sorted(uid for uid, state in states.items() if state == "correct")
    if quality["critical_error"] is True:
        business = "unsatisfied"
    elif not units or any(state in ("pending", "unjudgeable") for state in states.values()) or quality["critical_error"] is None:
        business = "unjudgeable"
    elif len(correct) == len(units):
        business = "satisfied"
    elif correct:
        business = "partial"
    else:
        business = "unsatisfied"

    def ratio(keys, numerator):
        if any(type(quality[key]) is not int for key in keys):
            return None
        total = sum(quality[key] for key in keys)
        return sum(quality[key] for key in numerator) / total if total else None

    return dict(business=business, correct=correct, units=units, quality=quality,
        faithfulness=ratio(("supported", "contradicted", "unsupported"), ("supported",)),
        context_relevance=ratio(("context_direct", "context_background", "context_irrelevant"),
                                ("context_direct", "context_background")))


def _latency(values):
    values = sorted(value for value in values if value is not None)
    return dict(n=len(values), **{f"p{p}": values[math.ceil(len(values) * p / 100) - 1] if values else None
                                   for p in (50, 95, 99)})


def report(runs, review, output, scores=()):
    review = Path(review)
    mapping = _load(review, "mapping.json")
    entries = mapping["answers"]
    ratings = defaultdict(list)
    for row in jsonl(review / "ratings.jsonl"):
        identity = entries.get(row["blind_id"])
        if identity is None or row["task_id"] != identity["task_id"]:
            raise EvaluationError("evaluation_invalid_review")
        ratings[row["blind_id"]].append(row)
    judgments = {}
    for code, identity in entries.items():
        rows = ratings[code]
        if (sorted(row["unit_id"] for row in rows if row["kind"] == "unit") !=
                sorted(mapping["units"][identity["task_id"]]) or
                sum(row["kind"] == "quality" for row in rows) != 1):
            raise EvaluationError("evaluation_invalid_review")
        for row in rows:
            if row["kind"] == "unit":
                if row["verdict"] not in ("pending", "unjudgeable", "correct", "omitted", "wrong"):
                    raise EvaluationError("evaluation_invalid_review")
            elif row["kind"] == "quality":
                for key in ("supported", "contradicted", "unsupported", "unobservable", "context_direct",
                            "context_background", "context_irrelevant", "context_unobservable"):
                    if row[key] is not None and (type(row[key]) is not int or row[key] < 0):
                        raise EvaluationError("evaluation_invalid_review")
                if ((row["critical_error"] is not None and type(row["critical_error"]) is not bool) or
                        row["answer_relevance"] not in (None, 0, 1, 2)):
                    raise EvaluationError("evaluation_invalid_review")
            else:
                raise EvaluationError("evaluation_invalid_review")
        judgments[identity["run_id"], identity["arm"]] = verdict(rows)
    stage_reports = [_load(directory, "score.json") for directory in scores]
    if any(not score.get("active") or not score.get("configuration") for score in stage_reports):
        raise EvaluationError("evaluation_score_identity_missing")
    items = []
    for path in runs:
        pair = _load(path, "pair.json")
        if pair["run_id"] not in mapping["runs"]:
            raise EvaluationError("evaluation_review_run_mismatch")
        trajectory_path = Path(path) / "trajectory.jsonl"
        trajectory = jsonl(trajectory_path) if trajectory_path.exists() else []
        arms = {}
        for arm in ("single", "multi"):
            result = _load(path, arm + ".json")
            judgment = judgments.get((pair["run_id"], arm))
            events = trajectory if arm == "multi" else []
            model_requests = [event for event in events if event["kind"] == "model_request"]
            replies = [event for event in events if event["kind"] == "model_response" and event["state"] == "ok"]
            tool_requests = [event for event in events if event["kind"] == "tool_request"]
            usage = ([r.get("usage") for r in result["rounds"]] if "rounds" in result
                     else [reply["data"].get("usage") for reply in replies] if arm == "multi"
                     else [result.get("usage")] if result.get("model_responses", result["run_status"] == "completed")
                     else [])
            seconds = result.get("elapsed_seconds")
            totals = {key: sum(entry[key] for entry in usage if entry and entry.get(key) is not None)
                      if any(entry and entry.get(key) is not None for entry in usage) else None
                      for key in ("input_tokens", "output_tokens")}
            local_calls = result.get("calls")
            search_calls = (sum(event["kind"] == "search_start" for event in events) if events else
                            sum(call.get("tool") == "search_knowledge" for call in local_calls)
                            if local_calls is not None else 0 if arm == "single" else None)
            model_attempts = result.get("model_attempts", len(model_requests) if events else
                                        len(usage) if result["run_status"] == "completed" else None)
            tool_attempts = (len(tool_requests) if events else len(local_calls) if local_calls is not None
                             else 0 if arm == "single" else None)
            arms[arm] = dict(status=result["run_status"], stop_reason=result.get("stop_reason"),
                             elapsed_seconds=seconds,
                             search_calls=search_calls, model_attempts=model_attempts,
                             tool_attempts=tool_attempts, model_rounds=len(usage) if arm == "single" or
                             events or "rounds" in result else None,
                             equivalent_seconds=seconds + pair["seed_seconds"] if seconds is not None else None,
                             usage=totals, usage_rounds=sum(entry is not None for entry in usage),
                             observed_rounds=len(usage), judgment=judgment, answer=result.get("answer"))
        a, b = (arms[arm]["judgment"] for arm in ("single", "multi"))
        delta = None
        if a and b:
            gained = sorted(set(b["correct"]) - set(a["correct"]))
            lost = sorted(set(a["correct"]) - set(b["correct"]))
            order = {"unsatisfied": 0, "partial": 1, "satisfied": 2}
            outcome = None
            if a["business"] in order and b["business"] in order:
                difference = order[b["business"]] - order[a["business"]]
                outcome = "win" if difference > 0 else "loss" if difference < 0 else (
                    "mixed" if gained and lost else "win" if gained else "loss" if lost else "tie")
            delta = dict(gained=gained, lost=lost, outcome=outcome,
                         critical_error_before=a["quality"]["critical_error"],
                         critical_error_after=b["quality"]["critical_error"])
        stages = [dict(row, score_run_id=score["run_id"], gold_sha256=score["gold_sha256"],
                       qrels_sha256=score.get("qrels_sha256"))
                  for score in stage_reports
                  if (score["corpus_ref"] == pair["corpus_ref"] and
                      score.get("sources_sha256") == pair["sources_sha256"] and
                      score.get("active") == pair["active"] and
                      score.get("dataset_version_digest") == pair.get("dataset_version_digest") and
                      score.get("configuration") == pair["configuration"])
                  for row in score["rows"] if row["id"] in pair["probe_ids"] and
                  (not pair.get("probe_request_sha256") or row["id"] in score.get("probe_request_sha256", {}) and
                   score["probe_request_sha256"][row["id"]] == pair["probe_request_sha256"].get(row["id"]))]
        attention = None
        card = mapping.get("rubrics", {}).get(pair["task_id"], {})
        locations = Path(path) / "source-locations.json"
        if locations.exists() and pair["status"] != "seed_failed":
            attention = observed_excerpt_rounds(card, _load(path, "source-locations.json"),
                _load(path, "seed.json")["evidence"], jsonl(Path(path) / "observations.jsonl"))
        items.append(dict(task_id=pair["task_id"], family=pair["family"], source=pair["source"], split=pair["split"],
            run_id=pair["run_id"], dataset_version_digest=pair.get("dataset_version_digest"),
            arms=arms, delta=delta, stages=stages, trajectory=trajectory,
            calls=dict(Counter(row["kind"] for row in trajectory)), observed_excerpts=attention,
            route=route_metrics(card.get("routes", []), trajectory)))
    if len({row["run_id"] for row in items}) != len(items):
        raise EvaluationError("evaluation_duplicate_run")
    groups = defaultdict(list)
    for item in items:
        for field in ("source", "split", "family"):
            groups[field, item[field]].append(item)
    summary = []
    for (field, value), group in groups.items():
        for name in ("single", "multi"):
            arms = [row["arms"][name] for row in group]
            business = Counter(arm["judgment"]["business"] if arm["judgment"] else arm["status"] for arm in arms)
            summary.append(dict(field=field, value=value, arm=name, n=len(arms),
                satisfied=business["satisfied"], business=dict(business),
                latency=_latency([a["equivalent_seconds"] for a in arms]),
                completed_latency=_latency([a["equivalent_seconds"] for a in arms if a["status"] == "completed"])))
    path = new_output(output)
    linked = {stage["score_run_id"] for item in items for stage in item["stages"]}
    write_json(path / "report.json", dict(rows=items, summary=summary,
        unmatched_score_runs=sorted({score["run_id"] for score in stage_reports} - linked)))
    from .evaluation_report import _literal
    with create_text(path / "report.md") as stream:
        stream.write("# 配对评测\n\n" + "\n".join(
            _literal(f"{row['field']} {row['value']} {row['arm']} · 满足 {row['satisfied']}/{row['n']}")
            for row in summary) + "\n")
    return 0
