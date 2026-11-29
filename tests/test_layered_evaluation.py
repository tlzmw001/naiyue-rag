from hashlib import sha256
from pathlib import Path
import json

import pytest

from naiyue_rag.cli import main
from naiyue_rag.serving import RetrievalService
from naiyue_rag.validation.evaluation_inputs import EvaluationError
from naiyue_rag.validation.evaluation_score import evidence, measure, score
from naiyue_rag.validation.evaluation_stages import bind_index, manifest_for, open_bundle, run_stages
from test_application_runtime import runtime_job, native_query, offline, safe_ambient


def test_evidence_prefix_requires_complete_union_and_frozen_grades():
    source = "abcdef"
    identity = ("doc.md", sha256(source.encode()).hexdigest())
    unit = [[(*identity, 1, 5)]]
    left, right = [(*identity, 1, 3)], [(*identity, 3, 5)]
    result = measure([left, left, right], unit, 3, [2, 2, 1], [2, 2, 2])
    assert result["recall"] == 1
    assert result["rr"] == 1 / 3
    assert result["precision"] == 2 / 3
    assert 0 < result["ndcg"] < 1
    assert measure([right], unit, 1)["recall"] == 0


def _unexpected(*args, **kwargs):
    pytest.fail("evaluation must not build or publish an index")


def test_reuses_published_index_and_scores_saved_results(runtime_job, tmp_path, monkeypatch):
    runtime, _, settings = runtime_job
    corpus_file = tmp_path / "corpus.json"
    corpus_file.write_text(json.dumps(dict(schema_version=1, corpus_ref="fixture",
                                           sources=[{"source_path": "fixture.md", "source_sha256": "0" * 64}])))
    with pytest.raises(EvaluationError, match="evaluation_no_active_version"):
        bind_index(settings, corpus_file)
    published = runtime.ingest(expected_revision=0)["active"]
    bundle = open_bundle(settings, published["version"]["bundle_id"])
    corpus_file.write_text(json.dumps(dict(schema_version=1, corpus_ref="fixture", sources=manifest_for(bundle))))
    questions = tmp_path / "questions.jsonl"
    questions.write_text('{"id":"p1","query":"feature_x threshold TC-01"}\n')
    monkeypatch.setattr(RetrievalService, "ingest", _unexpected)
    monkeypatch.setattr(RetrievalService, "open_git_sync", _unexpected)
    for name in ("a", "b"):
        run = tmp_path / name
        assert run_stages(settings, questions, corpus_file, run) == 0
        summary = json.loads((run / "run.json").read_text())
        stage = json.loads((run / "stages.jsonl").read_text())
        assert summary["active"] == published
        assert stage["trace_id"] and stage["fusion"] and stage["final"]
    labels = tmp_path / "labels"
    assert evidence(settings, [tmp_path / "a", tmp_path / "b"], labels) == 0
    gold_file = labels / "gold.jsonl"
    row = json.loads(gold_file.read_text())
    final = json.loads((tmp_path / "a" / "results.jsonl").read_text())["result"]["evidence"][0]
    source = {key: final[key] for key in ("source_path", "source_sha256")}
    source.update({key: final["body_span"][key] for key in ("start_char", "end_char")})
    source["quote"] = final["body"]
    row.update(review_status="reviewed", answerable=True,
               required_units=[dict(unit_id="must", alternatives=[source])])
    gold_file.write_text(json.dumps(row) + "\n")
    original_read_text = Path.read_text

    def read_text(path, encoding=None, **kwargs):
        if path == gold_file.parent / "source-snapshots/manifest.json":
            assert encoding == "utf-8"
        return original_read_text(path, encoding=encoding, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    assert score(tmp_path / "a", gold_file, [1], tmp_path / "score") == 0
    scored = json.loads((tmp_path / "score/score.json").read_text())
    result = next(row for row in scored["rows"] if row["stage"] == "final")
    assert result["recall"] == 1 and result["first_rank"] == {"must": 1}
    assert runtime.documents()["active"] == published

    from dataclasses import replace
    with pytest.raises(EvaluationError, match="evaluation_index_configuration_mismatch"):
        bind_index(replace(settings, sparse=replace(settings.sparse, lowercase=not settings.sparse.lowercase)),
                   corpus_file)

    from naiyue_rag.validation.evaluation_dataset import jsonl
    candidates = jsonl(labels / "candidates.jsonl")
    candidate = candidates[0]["candidate_id"]
    qrels = labels / "qrels.jsonl"
    qrels.write_text(json.dumps(dict(id="p1", candidate_id="foreign", grade=2)))
    with pytest.raises(EvaluationError, match="evaluation_invalid_qrels"):
        score(tmp_path / "a", gold_file, [1], tmp_path / "foreign-score")
    qrels.write_text(json.dumps(dict(id="p1", candidate_id=candidate, grade=2)))
    assert score(tmp_path / "a", gold_file, [1], tmp_path / "incomplete-score") == 0
    pending = json.loads((tmp_path / "incomplete-score/score.json").read_text())
    assert all(row.get("ndcg") is None for row in pending["rows"])

    stage_file = tmp_path / "a/stages.jsonl"
    foreign_stage = json.loads(stage_file.read_text())
    stage_file.write_text(json.dumps(dict(foreign_stage, trace_id="different-search")))
    with pytest.raises(EvaluationError, match="evaluation_invalid_stages"):
        score(tmp_path / "a", gold_file, [1], tmp_path / "foreign-trace")


def test_offline_cli_dispatch_does_not_load_default_settings(monkeypatch, tmp_path):
    from naiyue_rag import cli
    from naiyue_rag.validation import evaluation_score
    monkeypatch.setattr(cli, "load_application_settings", _unexpected)
    calls = []
    monkeypatch.setattr(evaluation_score, "score", lambda *args: calls.append(args) or 0)
    assert main(["eval", "score", "--run", "run", "--gold", "gold", "--k", "1", "3",
                 "--output", str(tmp_path / "score")]) == 0
    assert calls[0][2] == [1, 3]


def test_pair_and_blind_report_use_one_seed_and_omit_review_from_model(runtime_job, tmp_path, monkeypatch):
    from dataclasses import replace
    from contextlib import asynccontextmanager
    from typing import ClassVar
    from langchain_core.language_models import BaseChatModel
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
    from langchain_core.outputs import ChatGeneration, ChatResult
    from naiyue_rag.validation import evaluation_pair, evaluation_review
    from naiyue_rag.validation.evaluation_dataset import jsonl, write_rows

    runtime, _, settings = runtime_job
    published = runtime.ingest(expected_revision=0)["active"]
    bundle = open_bundle(settings, published["version"]["bundle_id"])
    corpus = tmp_path / "corpus.json"
    corpus.write_text(json.dumps(dict(schema_version=1, corpus_ref="fixture", sources=manifest_for(bundle))))
    question = "feature_x threshold TC-01"
    retrieved = []
    original_search = evaluation_pair.search

    async def spy(*args):
        retrieved.append(args[1]["request"]["query"])
        return await original_search(*args)

    monkeypatch.setattr(evaluation_pair, "search", spy)
    monkeypatch.setattr(RetrievalService, "ingest", _unexpected)
    monkeypatch.setattr(RetrievalService, "open_git_sync", _unexpected)

    class Chat(BaseChatModel):
        inputs: ClassVar[list] = []
        with_tools: bool = False
        fail_after_tool: bool = False
        tool_text: bool = False

        @property
        def _llm_type(self):
            return "scripted"

        def bind_tools(self, tools, **options):
            return self.model_copy(update={"with_tools": bool(tools)})

        def _generate(self, messages, stop=None, run_manager=None, **options):
            self.inputs.append(messages)
            if self.tool_text:
                reply = AIMessage(content='<tool_call>{"name":"search_knowledge"}</tool_call>')
            elif self.with_tools and isinstance(messages[-1], HumanMessage):
                reply = AIMessage(content="", tool_calls=[
                    dict(name="search_knowledge", args={"query": "TC-01"}, id="search", type="tool_call")])
            elif self.fail_after_tool and isinstance(messages[-1], ToolMessage):
                raise RuntimeError("fixture model failure")
            else:
                reply = AIMessage(content="引用原文中的 threshold")
            reply.usage_metadata = dict(input_tokens=100, output_tokens=10, total_tokens=110)
            return ChatResult(generations=[ChatGeneration(message=reply)])

    @asynccontextmanager
    async def model_session(registry, model_id, catalog):
        yield Chat(fail_after_tool=model_id == "failure", tool_text=model_id == "tool-text")

    card = dict(id="sample", family="sample", split="dev", source="synthetic", probe_ids=["probe"],
                query=question, corpus_ref="fixture", focus="review-only sentinel")
    monkeypatch.setattr(evaluation_pair, "model_session", model_session)
    monkeypatch.setattr(evaluation_pair, "scenarios", lambda _: {"sample": card})
    pair = tmp_path / "pair"
    assert evaluation_pair.run_pair(settings, "", "sample", corpus, "chat", pair) == 0
    assert retrieved == [question]
    received = [next(m.content for m in messages if isinstance(m, HumanMessage)) for messages in Chat.inputs]
    assert len(received) == 3 and len(set(received)) == 1
    assert all("review-only sentinel" not in str(messages) for messages in Chat.inputs)
    assert any(isinstance(messages[-1], ToolMessage) for messages in Chat.inputs)
    observations = jsonl(pair / "observations.jsonl")
    assert any(row["kind"] == "tool" and row["projection"]["evidence"] for row in observations)

    rubric = tmp_path / "rubric"
    write_rows(rubric, [dict(id="sample", units=[dict(id="rule", criterion="review-only sentinel")])])
    blind = tmp_path / "blind"
    assert evaluation_review.prepare_review([pair], rubric, blind) == 0
    answers = jsonl(blind / "blind.jsonl")
    assert len(answers) == 2 and all("arm" not in row and "model" not in row for row in answers)
    mapping = json.loads((blind / "mapping.json").read_text())["answers"]
    ratings = jsonl(blind / "ratings.jsonl")
    for row in ratings:
        if row["kind"] == "unit":
            row["verdict"] = "correct" if mapping[row["blind_id"]]["arm"] == "multi" else "omitted"
        else:
            row["critical_error"] = False
    ratings_file = blind / "ratings.jsonl"
    ratings_file.write_text("".join(json.dumps(row) + "\n" for row in ratings))
    report = tmp_path / "report"
    pair_meta = json.loads((pair / "pair.json").read_text())
    valid, foreign = tmp_path / "valid", tmp_path / "foreign"
    for directory in (valid, foreign):
        directory.mkdir()
        scores = {key: pair_meta[key] for key in ("active", "configuration", "corpus_ref", "sources_sha256")}
        if directory == foreign:
            scores["configuration"]["embedding"]["model"] = "other-model"
        (directory / "score.json").write_text(json.dumps(dict(scores, run_id=directory.name,
            gold_sha256="fixture", rows=[dict(id="probe", stage="final", recall=1)])))
    assert evaluation_review.report([pair], blind, report, [valid, foreign]) == 0
    row = json.loads((report / "report.json").read_text())["rows"][0]
    assert row["delta"]["gained"] == ["rule"] and row["delta"]["outcome"] == "win"
    assert row["calls"]["tool_request"] == 1
    assert [entry["score_run_id"] for entry in row["stages"]] == ["valid"]

    failure = tmp_path / "failed-pair"
    assert evaluation_pair.run_pair(settings, "", "sample", corpus, "failure", failure) == 2
    failure_review = tmp_path / "failed-blind"
    failure_report = tmp_path / "failed-report"
    assert evaluation_review.prepare_review([failure], rubric, failure_review) == 0
    assert evaluation_review.report([failure], failure_review, failure_report) == 0
    failed = json.loads((failure_report / "report.json").read_text())["rows"][0]["arms"]["multi"]
    assert failed["status"] == "error"
    assert (failed["model_attempts"], failed["model_rounds"], failed["search_calls"]) == (2, 1, 1)
    assert failed["usage"] == dict(input_tokens=100, output_tokens=10)

    protocol = tmp_path / "tool-text-pair"
    assert evaluation_pair.run_pair(settings, "", "sample", corpus, "tool-text", protocol) == 2
    for arm in ("single", "multi"):
        result = json.loads((protocol / f"{arm}.json").read_text(encoding="utf-8"))
        assert result["run_status"] == "error"
        assert result["stop_reason"] == "agent_invalid_tool_response"

    workspace = tmp_path / "nested"
    outside = tmp_path / "outside"
    shifted = replace(settings, config_path=str(workspace / "config.yaml"))
    # Test the actual pair output path independently of configured cache validation.
    monkeypatch.setattr(evaluation_pair, "isolated", lambda value: value)
    with pytest.raises(EvaluationError, match="evaluation_workspace_invalid"):
        evaluation_pair.run_pair(shifted, "", "sample", corpus, "chat", outside)
    assert not outside.exists()


def test_trajectory_keeps_failed_tool_in_precision_denominator():
    from naiyue_rag.validation.evaluation_trajectory import route_metrics

    events = [
        dict(kind="tool_request", event_id=uid, data={"name": name})
        for uid, name in [("find", "find_documents"), ("bad", "read_document"), ("read", "read_document")]
    ]
    events.extend(dict(kind="tool_result", parent=uid, state=status)
                  for uid, status in [("find", "ok"), ("bad", "failed"), ("read", "ok")])
    result = route_metrics([dict(id="find-then-read", groups=[["find_documents"], ["read_document"]])], events)
    assert result["recall"] == 1 and result["precision"] == 2 / 3
    assert result["f1"] == pytest.approx(0.8)


def test_stage_interrupt_keeps_published_index_and_aborts_batch(runtime_job, tmp_path, monkeypatch):
    from naiyue_rag.validation import evaluation_stages

    runtime, _, settings = runtime_job
    published = runtime.ingest(expected_revision=0)["active"]
    bundle = open_bundle(settings, published["version"]["bundle_id"])
    corpus = tmp_path / "corpus.json"
    corpus.write_text(json.dumps(dict(schema_version=1, corpus_ref="fixture", sources=manifest_for(bundle))))
    questions = tmp_path / "questions.jsonl"
    questions.write_text('{"id":"p1","query":"feature_x threshold"}\n')

    def interrupt(task):
        task.close()
        raise KeyboardInterrupt

    monkeypatch.setattr(evaluation_stages.asyncio, "run", interrupt)
    monkeypatch.setattr(RetrievalService, "ingest", _unexpected)
    output = tmp_path / "interrupted"
    with pytest.raises(KeyboardInterrupt):
        run_stages(settings, questions, corpus, output)
    row = json.loads((output / "run.json").read_text())
    assert row["status"] == "aborted" and row["remaining_ids"] == ["p1"]
    assert runtime.documents()["active"] == published


def test_evaluation_jsonl_keeps_unicode_line_separator(tmp_path):
    from naiyue_rag.validation.evaluation_dataset import jsonl, write_rows
    rows = [{"body": "需求\u2028规则"}]
    write_rows(tmp_path / "rows.jsonl", rows)
    assert jsonl(tmp_path / "rows.jsonl") == rows


def test_marked_evaluation_output_is_excluded_from_markdown_ingestion(tmp_path):
    from naiyue_rag.ingestion.markdown_loader import MarkdownLoader
    from naiyue_rag.validation.evaluation_dataset import new_output
    export = new_output(tmp_path / "evaluation")
    (export / "reports").mkdir()
    (export / "reports/report.md").write_text("# offline review")
    (tmp_path / "knowledge.md").write_text("# real knowledge")
    loader = MarkdownLoader(tmp_path, "default", 4096)
    assert [doc.metadata["source_path"] for doc in loader.load_all()] == ["knowledge.md"]
    assert MarkdownLoader(export / "reports", "default", 4096).load_all() == []


def test_route_dependencies_require_different_model_responses():
    from naiyue_rag.validation.evaluation_trajectory import route_metrics
    events = [
        dict(kind="tool_request", event_id=uid, parent="same-response", data={"name": name})
        for uid, name in [("find", "find_documents"), ("read", "read_document")]
    ]
    events.extend(dict(kind="tool_result", parent=uid, state="ok") for uid in ("find", "read"))
    result = route_metrics([dict(id="find-then-read", groups=[["find_documents"], ["read_document"]])], events)
    assert result["recall"] == 0.5


def test_trajectory_does_not_claim_partial_citation_is_complete():
    from naiyue_rag.validation.evaluation_trajectory import observed_excerpt_rounds
    metadata = dict(sha256="abc", line_starts=[0], line_endings=[0], characters=4)
    card = dict(units=[dict(id="rule", basis="corpus", refs=["a", "b"])],
                source_refs={key: dict(role="corpus", path=key + ".md", lines=[1, 1]) for key in ("a", "b")})
    seed = dict(evidence=[dict(source_path="a.md", source_sha256="abc", body_span=dict(start_char=0, end_char=4))])
    coverage = observed_excerpt_rounds(card, {"a.md": metadata, "b.md": metadata}, seed, [])
    assert coverage["first_complete_round"] is None


def test_prepare_rejects_output_in_input_tree(tmp_path):
    from pathlib import Path
    import shutil
    from naiyue_rag.validation.evaluation_dataset import prepare, scenarios

    examples = Path(__file__).resolve().parents[1] / "examples"
    manifest = examples / "knowledge-tasks/v2/scenarios.json"
    source = tmp_path / "input"
    shutil.copytree(examples / "mock-v1", source)
    corpus = scenarios(manifest)["mock-q04"]["corpus_ref"]
    output = source / "knowledge" / "experiment"
    with pytest.raises(EvaluationError, match="evaluation_output_invalid"):
        prepare(manifest, corpus, source, output)
    assert not output.exists()
    prepared = tmp_path / "materials"
    prepare(manifest, corpus, source, prepared)
    from naiyue_rag.ingestion.markdown_loader import MarkdownLoader
    assert MarkdownLoader(prepared, "default", 1_000_000).load_all() == []
    assert MarkdownLoader(prepared / "attachments", "default", 1_000_000).load_all() == []
    assert MarkdownLoader(prepared / "knowledge", "default", 1_000_000).load_all()


def test_prepare_reads_agent_sources_as_utf8(tmp_path, monkeypatch):
    from naiyue_rag.validation import evaluation_dataset

    folder = tmp_path / "input"
    (folder / "agent-project").mkdir(parents=True)
    sources = folder / "agent-project/sources.json"
    sources.write_text('{"families":[{"corpus_ref":"历史变更"}]}', encoding="utf-8")
    monkeypatch.setattr(evaluation_dataset, "scenarios", lambda _: {
        "task": {"corpus_ref": "历史变更", "source": "agent_project"},
    })
    monkeypatch.setattr(evaluation_dataset, "git_materials", lambda root, family: (
        {"需求.md": family["corpus_ref"].encode("utf-8")}, {},
    ))
    original_read_text = Path.read_text

    def read_text(path, encoding=None, **kwargs):
        if path == sources and encoding is None:
            encoding = "ascii"
        return original_read_text(path, encoding=encoding, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    output = tmp_path / "prepared"
    evaluation_dataset.prepare(folder / "scenarios.json", "历史变更", folder, output)
    assert (output / "knowledge/需求.md").read_bytes() == "历史变更".encode("utf-8")
