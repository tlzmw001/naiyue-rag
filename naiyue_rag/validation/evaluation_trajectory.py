"""Explain which reviewed source excerpts became visible during an Agent run."""

from collections import defaultdict

from .evaluation_score import covered, interval


def _visible_spans(projection):
    if not projection:
        return []
    if "evidence" in projection:
        return [span for item in projection["evidence"] for span in _visible_spans(item)]
    if "body_span" in projection:
        return [interval(projection, projection["body_span"]),
                *(interval(projection, item["span"]) for item in projection.get("contexts", []))]
    if projection.get("span") and projection.get("text"):
        return [interval(projection, projection["span"])]
    return []


def observed_excerpt_rounds(card, sources, seed, observations):
    units = {}
    for unit in card.get("units", []):
        if unit.get("basis") != "corpus":
            continue
        locations = {}
        for name in unit["refs"]:
            ref = card["source_refs"][name]
            if ref["role"] != "corpus" or "lines" not in ref:
                continue
            path = ref["path"]
            if path not in sources:
                path += ".md"
            document = sources.get(path)
            if document is None:
                continue
            start, end = ref["lines"]
            offsets = document["line_starts"]
            if 1 <= start <= end <= len(offsets):
                stop = offsets[end] if end < len(offsets) else document["characters"]
                # The citation need not include the final line separator.
                stop -= document["line_endings"][end - 1]
                if offsets[start - 1] < stop:
                    locations[name] = (path, document["sha256"], offsets[start - 1], stop)
        groups = unit.get("ref_groups", [unit["refs"]])
        alternatives = [[locations[name] for name in group] for group in groups
                        if group and all(name in locations for name in group)]
        if alternatives:
            units[unit["id"]] = alternatives
    if not units:
        return None
    progress = []
    parts = _visible_spans(seed)
    seen = set()

    def append(round_number):
        current = {uid for uid, groups in units.items()
                   if any(len(covered(parts, [[span] for span in group])) == len(group)
                          for group in groups)}
        progress.append(dict(round=round_number, newly_visible=sorted(current - seen), visible=sorted(current)))
        seen.update(current)

    append(0)
    tools = {tuple(row["identity"]): row["projection"] for row in observations if row["kind"] == "tool"}
    for row in observations:
        if row["kind"] != "model_input":
            continue
        parts.extend(span for identity in row["tools"] for span in _visible_spans(tools.get(tuple(identity))))
        append(row["round"])
    complete = next((row["round"] for row in progress if len(row["visible"]) == len(units)), None)
    return dict(scored_units=sorted(units), rounds=progress, first_complete_round=complete)


def route_metrics(routes, events):
    """Match alternative reference paths with explicit ordered dependency groups."""
    if not routes or not events:
        return None
    results = {event["parent"]: event["state"] for event in events if event["kind"] == "tool_result"}
    calls = [event for event in events if event["kind"] == "tool_request"]
    if not calls:
        return None
    # Tools emitted by one model response cannot depend on one another.
    responses = {event["event_id"]: i for i, event in enumerate(events)
                 if event["kind"] == "model_response"}
    if responses and any(event.get("parent") not in responses for event in calls):
        return None
    if not responses:
        responses = {event.get("parent", event["event_id"]): i for i, event in enumerate(calls)}
    best = None
    for route in routes:
        used = set()
        matched, cursor = 0, -1
        required = sum(len(group) for group in route["groups"])
        if not required:
            continue
        for group in route["groups"]:
            end = cursor
            for name in group:
                for i, event in enumerate(calls):
                    round_index = responses[event.get("parent", event["event_id"])]
                    if (round_index > cursor and i not in used and event["data"]["name"] == name
                            and results.get(event["event_id"]) == "ok"):
                        used.add(i)
                        matched += 1
                        end = max(end, round_index)
                        break
            cursor = end
        precision, recall = matched / len(calls), matched / required
        result = dict(route_id=route["id"], matched=matched, tried=len(calls), required=required,
                      precision=precision, recall=recall,
                      f1=2 * precision * recall / (precision + recall) if matched else 0)
        key = (matched == required, result["f1"], matched)
        if best is None or key > best[0]:
            best = (key, result)
    return best[1] if best else None
