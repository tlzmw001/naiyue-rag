"""Run fixed probes against one already published, isolated index."""

import asyncio
from dataclasses import replace
import json
from pathlib import Path
import time
from uuid import uuid4

from ..core.errors import EncodingError, QueryJobError, SettingsError, StorageError
from ..core.model_registry import load_model_registry
from ..encoding.sparse_tokenizer import tokenizer_fingerprint
from ..serving import RetrievalService
from ..serving.control import RetrievalError
from ..serving.knowledge_access import LocalKnowledgeAccess
from ..storage.bundle_store import BundleStore
from ..storage.index_catalog import IndexCatalog
from .evaluation_dataset import child, verified, write_rows
from .evaluation_inputs import EvaluationError, digest, read_questions
from .evaluation_report import create_text, write_json, write_reports
from .evaluation_run import STOP_CODES, _configuration, _now, _output_directory, _validate_result


def isolated(settings):
    root = Path(settings.config_path).parent.resolve()
    writable = (settings.data_root, settings.storage.storage_root, settings.sparse.cache_dir,
                settings.trace.path_at(settings.data_root))
    knowledge = Path(settings.knowledge_base_root)
    for value in writable:
        path = Path(value)
        if (path.resolve() != path or not path.is_relative_to(root) or path == root or
                path.is_relative_to(knowledge)):
            raise EvaluationError("evaluation_workspace_invalid")
    return replace(settings, git_sync=None)


def open_bundle(settings, bundle_id):
    try:
        return BundleStore(settings.storage).load(bundle_id)
    except StorageError as error:
        raise EvaluationError(error.code) from None


def manifest_for(bundle):
    return sorted([dict(source_path=d.metadata["source_path"],
                        source_sha256=d.metadata["source_sha256"]) for d in bundle.documents],
                  key=lambda row: row["source_path"])


def bind_index(settings, corpus_file):
    corpus_file = Path(corpus_file).absolute()
    if corpus_file.resolve() != corpus_file:
        raise EvaluationError("evaluation_invalid_material_path")
    corpus = json.loads(corpus_file.read_text(encoding="utf-8"))
    if corpus["schema_version"] != 1 or not corpus["sources"]:
        raise EvaluationError("evaluation_invalid_materials")
    expected = sorted(corpus["sources"], key=lambda row: row["source_path"])
    try:
        active = IndexCatalog(settings.storage).read()
    except StorageError as error:
        raise EvaluationError(error.code) from None
    if active is None:
        raise EvaluationError("evaluation_no_active_version")
    bundle = open_bundle(settings, active.version.bundle_id)
    actual = manifest_for(bundle)
    if actual != expected:
        raise EvaluationError("evaluation_corpus_mismatch")
    registry = load_model_registry(settings)
    encoding = registry.encoding_settings()
    version = active.version
    try:
        tokenizer_id = tokenizer_fingerprint(settings.sparse)
    except EncodingError as error:
        raise EvaluationError(error.code) from None
    if (tokenizer_id != version.tokenizer_id or
            encoding.model_space_id != version.model_space_id or
            encoding.representation_id != version.representation_id or
            bundle.ingestion_settings != settings.ingestion or
            (version.bm25_k1, version.bm25_b) != (settings.bm25.k1, settings.bm25.b)):
        raise EvaluationError("evaluation_index_configuration_mismatch")
    return corpus, active.to_dict(), bundle, _configuration(settings, registry)


async def search(access, question, active):
    result = await access.search_knowledge(**question["request"], expected_revision=active["revision"])
    trace = result.pop("candidate_trace", {})
    if result["active"] != active:
        raise EvaluationError("evaluation_version_changed")
    _validate_result(result, question)
    if trace and trace["final"] != [item["chunk_id"] for item in result["evidence"]]:
        raise EvaluationError("evaluation_invalid_response")
    trace["stage_states"] = {}
    for name in ("dense", "sparse", "fusion", "rerank", "final"):
        entries = trace.get(name)
        if name == "final" and entries is None:
            entries = result["evidence"]
        state = "ok" if entries else "empty"
        if entries is None:
            state = "skipped" if name == "rerank" and name in trace else "unobserved"
        trace["stage_states"][name] = state
    return result, trace


def spans(bundle):
    for chunk in bundle.chunks:
        meta = chunk.metadata
        yield dict(chunk_id=chunk.id, source_path=meta["source_path"],
                   source_sha256=meta["source_sha256"], body_span=meta["body_span"],
                   body=chunk.text, contexts=meta["contexts"])


def attachment_text(corpus_file, corpus, ref):
    if ref is None:
        return ""
    entry = corpus["attachments"].get(ref)
    if entry is None:
        raise EvaluationError("evaluation_missing_attachment")
    root = Path(corpus_file).resolve().parent
    path = child(root, entry["path"])
    if not path.is_relative_to(root / "attachments"):
        raise EvaluationError("evaluation_invalid_material_path")
    return verified(path.read_bytes(), entry["sha256"]).decode("utf-8")


async def _run(settings, questions, meta, path):
    rows = []
    with RetrievalService(settings) as runtime, create_text(path / "results.jsonl") as results, \
            create_text(path / "stages.jsonl") as stages:
        access = LocalKnowledgeAccess(runtime, capture_candidates=True)
        for question in questions:
            started = time.monotonic()
            row = {key: value for key, value in question.items() if key != "request"}
            stop = False
            try:
                result, trace = await search(access, question, meta["active"])
                row.update(status="success", result=result)
                stages.write(json.dumps(dict(id=row["id"], request_sha256=row["request_sha256"],
                                             **trace), ensure_ascii=False) + "\n")
                stages.flush()
                meta["completed"] += 1
            except (QueryJobError, RetrievalError, SettingsError, StorageError, EvaluationError) as error:
                row.update(status="error", error={"code": error.code})
                meta["failed"] += 1
                stop = error.code in STOP_CODES or isinstance(error, SettingsError)
            row["elapsed_seconds"] = time.monotonic() - started
            rows.append(row)
            results.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
            results.flush()
            meta["remaining_ids"].remove(row["id"])
            write_json(path / "run.json", meta)
            if stop:
                meta["status"] = "aborted"
                break
    return rows


def run_stages(settings, questions_file, corpus_file, output):
    settings = isolated(settings)
    from .curation_publish import version_for_input
    dataset_version = version_for_input(questions_file)
    if dataset_version and version_for_input(corpus_file) != dataset_version:
        raise EvaluationError("curation_corpus_version_mismatch")
    source = read_questions(questions_file)
    questions = source["questions"]
    corpus, active, bundle, config = bind_index(settings, corpus_file)
    if dataset_version:
        question_path = Path(questions_file).absolute()
        # The verified version stores each test suite under its own corpus.
        if question_path.parent.parent.name != corpus["corpus_ref"]:
            raise EvaluationError("evaluation_corpus_mismatch")
        document_ids = {doc.id for doc in bundle.documents}
        for question in questions:
            if any(not set(question["request"].get(key, [])) <= document_ids
                   for key in ("scope_document_ids", "exclude_document_ids")):
                raise EvaluationError("curation_unknown_document_id")
    path = _output_directory(output, settings)
    depths = dict(dense=settings.hybrid.dense_top_k, sparse=settings.hybrid.sparse_top_k,
                  fusion=settings.hybrid.fusion_top_k,
                  rerank=settings.rerank.settings.top_k if settings.rerank.settings.enabled else None,
                  final=min(settings.hybrid.fusion_top_k, settings.rerank.settings.top_k))
    meta = dict(schema_version=1, run_id=uuid4().hex, stage="final_evidence",
                rank_limit=depths["final"], depths=depths, active=active, configuration=config,
                corpus_ref=corpus["corpus_ref"], source_manifest=manifest_for(bundle),
                sources_sha256=digest(manifest_for(bundle)), questions_sha256=source["sha256"],
                questions=[{key: row[key] for key in ("id", "request_sha256")} for row in questions],
                remaining_ids=[row["id"] for row in questions], started_at=_now(),
                completed=0, failed=0, status="running")
    if dataset_version:
        meta["dataset_version_digest"] = dataset_version
    write_json(path / "run.json", meta)
    try:
        write_rows(path / "index-spans.jsonl", spans(bundle))
        rows = asyncio.run(_run(settings, questions, meta, path))
        latest = IndexCatalog(settings.storage).read()
        if latest is None or latest.to_dict() != active:
            meta.update(status="aborted", error={"code": "evaluation_version_changed"})
        if meta["status"] == "running":
            meta["status"] = "partial" if meta["failed"] else "completed"
        write_reports(path, meta, rows)
    except BaseException:
        meta["status"] = "aborted"
        raise
    finally:
        meta["finished_at"] = _now()
        write_json(path / "run.json", meta)
    return 0 if meta["status"] == "completed" else 2
