"""Prepare frozen evaluation inputs without connecting to a service."""

from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

from ..core.evaluation_boundary import EVALUATION_MARKER, MATERIALS_MARKER
from .evaluation_inputs import EvaluationError, read_questions
from .evaluation_report import create_text, write_json


def sha(raw):
    return sha256(raw).hexdigest()


def jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").split("\n")
            if line.strip()]


def write_rows(path, rows):
    with create_text(path) as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def new_output(path, *, marker=EVALUATION_MARKER):
    path = Path(path).absolute()
    if path.resolve() != path or any(part.is_symlink() for part in (path, *path.parents)):
        raise EvaluationError("evaluation_output_invalid")
    if path.exists():
        raise EvaluationError("evaluation_output_exists")
    path.mkdir(parents=True, mode=0o700)
    (path / marker).touch(mode=0o600, exist_ok=False)
    return path


def child(root, relative):
    rel = PurePosixPath(relative)
    if (rel.is_absolute() or rel.as_posix() != relative or not rel.parts or
            ".." in rel.parts or "\\" in relative or ":" in relative):
        raise EvaluationError("evaluation_invalid_material_path")
    result = root.joinpath(*rel.parts)
    if result.resolve() != result:
        raise EvaluationError("evaluation_invalid_material_path")
    return result


def verified(raw, expected):
    if sha(raw) != expected:
        raise EvaluationError("evaluation_material_digest_mismatch")
    raw.decode("utf-8")
    return raw


def scenarios(path):
    path = Path(path).resolve()
    manifest = json.loads(path.read_text(encoding="utf-8"))
    root = path.parent.parent
    tasks, loaded, probes = {}, {}, {}
    assigned = set()
    groups = {}
    for record in manifest["scenarios"]:
        uid = record["task_id"]
        source = manifest["sources"][record["source"]]
        allowed_root = path.parent if record["source"] == "private_trace" else root
        files = {row["tasks"] for row in source["task_sets"]}
        matches = []
        for filename in sorted(files):
            candidate = (path.parent / filename).resolve()
            if not candidate.is_relative_to(allowed_root):
                raise EvaluationError("evaluation_invalid_material_path")
            if candidate not in loaded:
                loaded[candidate] = jsonl(candidate)
            matches.extend(row for row in loaded[candidate] if row["id"] == uid)
        if uid in tasks or len(matches) != 1:
            raise EvaluationError("evaluation_invalid_scenarios")
        task = matches[0]
        split = record["split"]
        if groups.setdefault(task["family"], split) != split:
            raise EvaluationError("evaluation_invalid_scenarios")
        mapped = record["probe_ids"]
        if len(set(mapped)) != len(mapped) or assigned.intersection(mapped):
            raise EvaluationError("evaluation_invalid_scenarios")
        template = source["questions_template"]
        if template and (mapped or record["source"] != "private_trace"):
            location = (path.parent / template.format(corpus_ref=task["corpus_ref"])).resolve()
            if not location.is_relative_to(allowed_root):
                raise EvaluationError("evaluation_invalid_material_path")
            if location not in probes:
                probes[location] = {row["id"]: row["request_sha256"] for row in read_questions(location)["questions"]}
            if not set(mapped) <= probes[location].keys():
                raise EvaluationError("evaluation_invalid_scenarios")
        elif mapped:
            raise EvaluationError("evaluation_invalid_scenarios")
        assigned.update(mapped)
        tasks[uid] = task | record | {"probe_request_sha256": {
            probe: probes[location][probe] for probe in mapped
        }}
    if assigned != set().union(*probes.values()):
        raise EvaluationError("evaluation_invalid_scenarios")
    return tasks


def git_materials(root, family):
    def read(commit, entry):
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise EvaluationError("evaluation_invalid_materials")
        child(root, entry["path"])
        raw = subprocess.run(
            ["git", "-C", str(root), "show", commit + ":" + entry["path"]],
            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        ).stdout
        return verified(raw, entry["sha256"])

    docs = {row["output"]: read(family["base"], row) for row in family["corpus"]}
    entry = family["attachment"]
    raw = read(family["change"], entry)
    excerpt = b"".join(raw.splitlines(keepends=True)[entry["start"] - 1:entry["end"]])
    return docs, {family["attachment_ref"]: verified(excerpt, entry["excerpt_sha256"])}


def mock_materials(root):
    docs, attachments = {}, {}
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    for row in manifest["documents"]:
        raw = verified(child(root, row["path"]).read_bytes(), row["sha256"])
        if row["document_id"] == "MOCK-TASK-004":
            attachments["mock-req-004"] = raw
        else:
            filename = PurePosixPath(row["path"]).relative_to("knowledge").as_posix()
            docs[filename] = raw
    return docs, attachments


def public_sources(root, sources_file, *names):
    guide = sources_file.read_text(encoding="utf-8")
    for name in names:
        line = next(line for line in guide.splitlines() if line.startswith(f"| [{name}]"))
        fingerprint = re.search(r"`([0-9a-f]{64})`", line)[1]
        yield verified(child(root, name).read_bytes(), fingerprint).decode("utf-8")


def ebt_materials(root, guide, attachment_ids):
    cases, requirements = public_sources(root, guide, "test_case.csv", "requirements.csv")
    docs = {f"EBT-CASE-{item['id']}.md": f"# EBT-CASE-{item['id']}\n\n{item['text']}\n".encode()
            for item in csv.DictReader(cases.splitlines(keepends=True))}
    attachments = {}
    for item in csv.DictReader(requirements.splitlines(keepends=True)):
        uid = f"ebt-req-{item['id']}"
        if uid in attachment_ids:
            attachments[uid] = f"# EBT-REQ-{item['id']}\n\n{item['text']}\n".encode()
    return docs, attachments


def safa_materials(root, guide):
    old, new = (json.loads(raw) for raw in public_sources(
        root, guide, "V0-simplified.json", "V1-simplified.json"))
    entries, edges = defaultdict(list), defaultdict(set)

    def filename(uid):
        return uid + ".md" if re.fullmatch(r"UAV-\d+", uid) else f"artifact-{sha(uid.encode())}.md"

    def walk(node, parent=None, kind="root-node"):
        uid = node["id"]
        yield uid, node, parent, kind
        for group_kind, group in node.get("children", {}).items():
            for item in group:
                yield from walk(item["DATA"], uid, group_kind)

    for tree in old["trees"].values():
        for uid, node, parent, kind in walk(tree["root-node"]):
            content = (node.get("name") or uid, node.get("description") or "",
                       kind, node.get("status") or "")
            entries[uid].append(content)
            if parent:
                edges[uid].add(("parent", parent, kind))
                edges[parent].add(("child", uid, kind))
    docs = {}
    for uid, parts in entries.items():
        filename_for_uid = filename(uid)
        lines = [f"# {filename_for_uid}", "", f"Original ID: {json.dumps(uid, ensure_ascii=False)}", ""]
        resolved = set(parts)
        for name, body, kind, status in sorted(resolved):
            lines.extend([f"## {name}", "", body, "", f"Type: {kind} · Status: {status}", ""])
        for direction in ("child", "parent"):
            if direction == "parent" and (not lines[-1].startswith("- child") or
                    not any(edge[0] == "parent" for edge in edges[uid])):
                lines.append("")
            for label, target, kind in sorted(edges[uid]):
                if label == direction:
                    lines.append(f"- {label} [{filename(target)}]({filename(target)}) ({kind})")
        if not edges[uid]:
            lines.append("")
        docs[filename_for_uid] = ("\n".join(lines) + "\n").encode()
    latest = [node for tree in new["trees"].values() for uid, node, _, _ in walk(tree["root-node"])
              if uid == "UAV-520"][0]
    attachment = f"# UAV-520 · {latest['name']}\n\n{latest['description']}\n".encode()
    return docs, {"safa-v1-uav-520": attachment}


def prepare(scenario_file, corpus_ref, source_root, output):
    tasks = [row for row in scenarios(scenario_file).values() if row["corpus_ref"] == corpus_ref]
    if not tasks:
        raise EvaluationError("evaluation_unknown_corpus")
    location = Path(scenario_file).resolve().parent
    root = Path(source_root).resolve()
    source = tasks[0]["source"]
    attachment_ids = {task["attachment_ref"] for task in tasks if "attachment_ref" in task}
    guide = location.parent / "v1" / "sources.md"
    if source == "agent_project":
        families = json.loads(
            (location / "agent-project/sources.json").read_text(encoding="utf-8")
        )["families"]
        family = next(row for row in families if row["corpus_ref"] == corpus_ref)
        docs, attachments = git_materials(root, family)
    elif source == "synthetic":
        docs, attachments = mock_materials(root)
    elif source == "public_ebt":
        docs, attachments = ebt_materials(root, guide, attachment_ids)
    elif source == "public_safa":
        docs, attachments = safa_materials(root, guide)
    else:
        raise EvaluationError("evaluation_use_frozen_corpus")
    if set(attachments) != attachment_ids:
        raise EvaluationError("evaluation_missing_attachment")
    target = Path(output).resolve()
    if target.is_relative_to(root):
        raise EvaluationError("evaluation_output_invalid")
    output = new_output(output, marker=MATERIALS_MARKER)
    if attachments:
        attachment_root = output / "attachments"
        attachment_root.mkdir(mode=0o700)
        (attachment_root / EVALUATION_MARKER).touch(mode=0o600, exist_ok=False)
    metadata = dict(schema_version=1, corpus_ref=corpus_ref, sources=[], attachments={})
    for path, raw in sorted(docs.items()):
        target = child(output, "knowledge/" + path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        metadata["sources"].append(dict(source_path=path, source_sha256=sha(raw)))
    for name, raw in attachments.items():
        path = f"attachments/{name}.md"
        target = child(output, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        metadata["attachments"][name] = dict(path=path, sha256=sha(raw))
    write_json(output / "corpus.json", metadata)
