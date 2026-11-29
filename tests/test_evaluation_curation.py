import pytest
from naiyue_rag.cli import main


def test_curation_cli_has_scan():
    import pytest
    with pytest.raises(SystemExit) as result:
        main(["eval", "curate", "scan", "--help"])
    assert result.value.code == 0


def test_scan_freezes_archive_and_recovers_batch(runtime_job, tmp_path, monkeypatch):
    import asyncio
    import json
    from types import SimpleNamespace
    from naiyue_rag.trace.writer import TraceWriter, payload
    from naiyue_rag.validation.curation_scan import scan
    runtime, _, settings = runtime_job
    active = runtime.ingest(expected_revision=0)["active"]
    bundle = active["version"]["bundle_id"]

    async def record():
        async with TraceWriter(settings.trace.path_at(settings.data_root), settings.trace) as writer:
            task = writer.start("case1", "原问", "新附件", scope=[], excluded=[])
            task.observe("snapshot", payloads=(payload("snapshot", dict(bundle_id=bundle, revision=1)),))
            task.observe("search_start", payloads=(payload("stage_output", dict(query="实际搜索", scope=[], excluded=[])),))
            assert await task.finish("completed", {"answer": "旧答"}) == "complete"
            for uid, question, searches, answer in (
                ("complete", "既有规则是什么？", ["规则"], "已提供依据"),
                ("followup", "旧规则和旧测试分别是什么？", ["规则", "旧测试"], "已补查测试"),
                ("gap", "有没有降级阈值？", ["降级阈值"], "资料未提供阈值"),
            ):
                other = writer.start(uid, question, "")
                other.observe("snapshot", payloads=(payload("snapshot", dict(bundle_id=bundle, revision=1)),))
                for query in searches:
                    other.observe("search_start", payloads=(payload("stage_output",
                        dict(query=query, scope=None, excluded=[])),))
                assert await other.finish("completed", {"answer": answer}) == "complete"

    asyncio.run(record())
    output = tmp_path / "curation"
    args = SimpleNamespace(output=output, task_id=["case1"], start=None, end=None, seed=None,
                           normal=None, interesting=None, resume=False, archive=None)
    assert scan(args, settings) == 0
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    window = dict(start=(now - timedelta(hours=1)).isoformat(), end=now.isoformat(), seed="fixed",
                  task_id=None, normal=10, interesting=10, resume=False, archive=None)
    for name in ("sample1", "sample2"):
        assert scan(SimpleNamespace(output=tmp_path / name, **window), settings) == 0
    manifests = [json.loads((tmp_path / name / "manifest.json").read_text())
                 for name in ("sample1", "sample2")]
    assert manifests[0]["selected"] == manifests[1]["selected"]
    assert manifests[0]["pools"]["interesting"] == {"population": 1, "selected": 1}
    assert set(manifests[0]["selected"]) == {"case1", "complete", "followup", "gap"}
    row = json.loads((output / "candidates/case1.json").read_text())
    assert row["question"] == "原问" and row["request"]["scope"] == []
    assert row["corpus_ref"] == bundle
    assert row["searches"] and not row["gaps"]
    args.task_id, args.resume = None, True
    assert scan(args, settings) == 0
    imported = tmp_path / "imported"
    args.output, args.archive, args.task_id, args.resume = imported, output / "archives/case1", ["case1"], False
    assert scan(args, settings) == 0
    assert json.loads((imported / "manifest.json").read_text())["source_kind"] == "online"

    from contextlib import contextmanager
    from naiyue_rag.validation import curation_scan
    from naiyue_rag.validation.trace_export import export_task
    from naiyue_rag.storage.trace_store import TraceReader
    external = tmp_path / "external"
    import shutil
    shutil.copytree(output / "archives/case1", external)
    interrupted = tmp_path / "interrupted"
    original_lock = curation_scan.writer_lock

    @contextmanager
    def stop_after_selection(path):
        if path.parent == interrupted:
            raise InterruptedError
        with original_lock(path):
            yield

    args.output, args.archive = interrupted, external
    with monkeypatch.context() as scoped:
        scoped.setattr(curation_scan, "writer_lock", stop_after_selection)
        with pytest.raises(InterruptedError):
            scan(args, settings)
    external.rename(tmp_path / "external-original")
    other_database = tmp_path / "other.sqlite3"

    async def record_other():
        async with TraceWriter(other_database, settings.trace) as writer:
            other = writer.start("case1", "另一个来源的原问", "")
            other.observe("snapshot", payloads=(payload("snapshot", dict(bundle_id=bundle, revision=1)),))
            assert await other.finish("completed", {"answer": "另一回答"}) == "complete"

    asyncio.run(record_other())
    export_task(TraceReader(other_database), "case1", external, diagnostic=True)
    args.archive, args.task_id, args.resume = None, None, True
    assert scan(args, settings) == 2
    result = json.loads((interrupted / "manifest.json").read_text())["results"]["case1"]
    assert result == {"status": "failed", "error": "curation_corrupt_export"}
    assert not (interrupted / "archives/case1").exists()

    # Previously collected batches can recover IDs from the original bundle.
    imported_corpus = imported / "corpora" / bundle / "corpus.json"
    legacy = json.loads(imported_corpus.read_text())
    expected_ids = legacy.pop("document_ids")
    imported_corpus.write_text(json.dumps(legacy))
    args.output = imported
    assert scan(args, settings) == 0
    assert json.loads(imported_corpus.read_text())["document_ids"] == expected_ids

    from naiyue_rag.validation.evaluation_inputs import EvaluationError
    from naiyue_rag.validation.curation_review import annotate, review
    from naiyue_rag.validation.curation_publish import export, version
    from naiyue_rag.validation.evaluation_dataset import scenarios
    from naiyue_rag.validation.evaluation_stages import run_stages
    from naiyue_rag.validation.evaluation_score import score

    frozen = output / "corpora" / bundle
    document = json.loads((frozen / "corpus.json").read_text())["sources"][0]
    body = (frozen / "knowledge" / document["source_path"]).read_text()
    proposal = dict(proposal_id="P1", kind="retrieval_probe", origin="observed", family="family1",
        evidence_refs=[row["evidence"][0]["id"]], search_event_id=next(iter(row["searches"])),
        draft={"id": "probe1"}, parent_task_id="task1",
        gold=dict(answerable=True, required_units=[dict(unit_id="u1", alternatives=[
            dict(document, start_char=0, end_char=1, quote=body[0])])]))
    task = dict(proposal_id="P2", kind="business_task", origin="observed", family="family1",
        evidence_refs=[row["evidence"][0]["id"]], draft={"id": "task1"},
        rubric=dict(source_refs={"attachment": {"role": "attachment", "path": "input.md", "lines": [1, 1]}},
                    units=[dict(id="u1", criterion="确认附件要求", basis="attachment", refs=["attachment"])]))
    draft = tmp_path / "draft.json"
    draft.write_text(json.dumps(proposal))
    with pytest.raises(EvaluationError, match="curation_gold_outside_scope"):
        annotate(SimpleNamespace(batch=output, candidate="case1", draft=draft,
                                config=None, model=None))
    from naiyue_rag.validation.curation_review import validate_gold
    identity = json.loads((frozen / "corpus.json").read_text())["document_ids"]
    doc_id = identity[document["source_path"]]
    sources = {(document["source_path"], document["source_sha256"]): body}
    validate_gold(proposal["gold"], sources, {"scope_document_ids": [doc_id]}, identity)
    with pytest.raises(EvaluationError, match="curation_gold_outside_scope"):
        validate_gold(proposal["gold"], sources,
                      {"scope_document_ids": [doc_id], "exclude_document_ids": [doc_id]}, identity)
    proposal["gold"] = dict(answerable=False, required_units=[])
    draft.write_text(json.dumps({"proposals": [proposal, task]}))
    assert annotate(SimpleNamespace(batch=output, candidate="case1", draft=draft,
                                    config=None, model=None)) == 0
    for pid in ("P1", "P2"):
        revision = json.loads((output / f"proposals/{pid}.json").read_text())["revision_digest"]
        assert review(SimpleNamespace(batch=output, proposal=pid, revision=revision,
            decision="accept", reviewer="reviewer", reason=None, target=None)) == 0
    release = tmp_path / "version"
    export_args = SimpleNamespace(batch=output, output=release, previous=None)
    assert export(export_args) == export(export_args) == 0
    assert version(release)["counts"]["added"] == 2
    tasks = scenarios(release / "scenarios.json")
    assert tasks["task1"]["scope_document_ids"] == [] and tasks["task1"]["probe_ids"] == ["probe1"]
    probe = release / "probes" / bundle / "linked"
    run = tmp_path / "run"
    def unexpected(*args, **kwargs):
        raise AssertionError("evaluation must reuse the published index")
    from naiyue_rag.serving import RetrievalService
    monkeypatch.setattr(RetrievalService, "ingest", unexpected)
    monkeypatch.setattr(RetrievalService, "open_git_sync", unexpected)
    assert run_stages(settings, probe / "questions.jsonl", release / f"corpora/{bundle}/corpus.json", run) == 0
    assert score(run, probe / "gold.jsonl", [1], tmp_path / "score") == 0

    from naiyue_rag.validation.curation_publish import signature
    prior_meta = version(release)
    prior_task = next(item for item in json.loads((release / "cases.json").read_text())
                      if item["draft"]["id"] == "task1")
    task["rubric"]["units"][0]["criterion"] = "确认附件指定的覆盖要求"
    task["change"] = dict(action="revise", target_id="task1", reason="澄清断言",
                          parent_version_digest=prior_meta["version_digest"],
                          previous_case_digest=signature(prior_task))
    draft.write_text(json.dumps(task))
    assert annotate(SimpleNamespace(batch=output, candidate="case1", draft=draft,
                                    config=None, model=None)) == 0
    pid = "P2"
    revision = json.loads((output / f"proposals/{pid}.json").read_text())["revision_digest"]
    assert review(SimpleNamespace(batch=output, proposal=pid, revision=revision,
        decision="accept", reviewer="reviewer", reason=None, target=None)) == 0
    with pytest.raises(EvaluationError, match="curation_invalid_output"):
        export(SimpleNamespace(batch=output, output=release / "nested", previous=release))
    assert version(release) == prior_meta
    with pytest.raises(EvaluationError, match="curation_baseline_unavailable"):
        export(SimpleNamespace(batch=output, output=tmp_path / "bad-baseline", previous=None,
                                baseline=tmp_path / "missing.json"))
    next_release = tmp_path / "version2"
    assert export(SimpleNamespace(batch=output, output=next_release, previous=release)) == 0
    assert version(next_release)["counts"]["revised"] == 1
    assert version(release)["version_digest"] == prior_meta["version_digest"]
    assert version(next_release)["parent"] == prior_meta["version_digest"]
    from naiyue_rag.validation.evaluation_dataset import jsonl
    assert jsonl(release / "lineage.jsonl")[0] == jsonl(next_release / "lineage.jsonl")[0]
    batch_copy = tmp_path / "batches" / "case"
    shutil.copytree(output, batch_copy)
    assert export(SimpleNamespace(batch=batch_copy, output=tmp_path / "versions" / "v2",
                                  previous=release)) == 0


    duplicate = proposal | {"proposal_id": "duplicate", "draft": {"id": "agent-context-utilization-p1"}}
    baseline_draft = tmp_path / "baseline-probe.json"
    baseline_draft.write_text(json.dumps(duplicate))
    assert annotate(SimpleNamespace(batch=output, candidate="case1", draft=baseline_draft,
                                    config=None, model=None)) == 0
    proposal_digest = json.loads((output / "proposals/duplicate.json").read_text())["revision_digest"]
    decision = SimpleNamespace(batch=output, proposal="duplicate", revision=proposal_digest,
                               decision="accept", reviewer="reviewer", reason=None, target=None)
    assert review(decision) == 0
    with pytest.raises(EvaluationError, match="curation_case_conflict"):
        export(SimpleNamespace(batch=output, output=tmp_path / "duplicate", previous=release))
    decision.decision, decision.target = "link_existing", "agent-context-utilization-p1"
    assert review(decision) == 0
    linked = tmp_path / "with-link"
    assert export(SimpleNamespace(batch=output, output=linked, previous=release)) == 0
    assert version(linked)["counts"]["linked"] == 1

    from contextlib import asynccontextmanager
    from naiyue_rag.agent import model as agent_model

    class FakeAnnotationModel:
        async def ainvoke(self, messages):
            supplied = json.loads(messages[-1].content)
            assert supplied["source_excerpts"] == []
            assert "旧答" not in messages[-1].content
            assert any(item["text"] == "实际搜索" for item in supplied["evidence"])
            return SimpleNamespace(text='{"proposals":[]}')

    @asynccontextmanager
    async def model_session(*args):
        yield FakeAnnotationModel()

    monkeypatch.setattr(agent_model, "open_agent_model", model_session)
    assert annotate(SimpleNamespace(batch=output, candidate="case1", draft=None,
                                    config=settings.config_path, model="fixture")) == 0



from test_application_runtime import runtime_job, native_query, offline, safe_ambient


def test_review_rejects_stale_revision(tmp_path):
    from types import SimpleNamespace
    from naiyue_rag.validation.curation_review import review
    from naiyue_rag.validation.evaluation_dataset import new_output
    from naiyue_rag.validation.evaluation_inputs import EvaluationError, digest
    from naiyue_rag.validation.evaluation_report import write_json
    import pytest

    batch = new_output(tmp_path / "batch")
    write_json(batch / "manifest.json", {})
    (batch / "proposals").mkdir()
    row = dict(proposal_id="P1", ready=True)
    write_json(batch / "proposals/P1.json", row | {"revision_digest": digest(row)})
    args = SimpleNamespace(batch=batch, decision="accept", proposal="P1", revision="old",
                           reviewer="reviewer", target=None, reason=None)
    with pytest.raises(EvaluationError, match="curation_stale_review"):
        review(args)
    args.revision = digest(row)
    assert review(args) == 0
    assert (batch / "decisions/P1.json").is_file()


def test_calibration_distinguishes_one_pass_followup_and_missing_material():
    from naiyue_rag.validation.evaluation_review import verdict
    from naiyue_rag.validation.evaluation_score import measure

    frontend = ("ui.md", "front", 1, 4)
    backend = ("snapshot.md", "back", 2, 5)
    units = [[frontend], [backend]]
    first = measure([[frontend]], units, 2)
    complete = measure([[frontend], [backend]], units, 2)
    assert first["recall"] == 0.5 and first["complete"] == 0
    assert complete["recall"] == 1 and complete["complete"] == 1

    def grade(*states, critical=False):
        quality = dict(kind="quality", critical_error=critical, **{
            key: None for key in ("supported", "contradicted", "unsupported",
                                  "context_direct", "context_background", "context_irrelevant")
        })
        rows = [dict(kind="unit", unit_id=str(i), verdict=state) for i, state in enumerate(states)]
        return verdict([*rows, quality])["business"]

    assert grade("correct", "correct") == "satisfied"
    assert grade("correct", "omitted") == "partial"
    assert grade("correct") == "satisfied"  # Acknowledged the verified source gap.
    assert grade("wrong", critical=True) == "unsatisfied"  # Invented the missing rule.


def test_curated_trials_bind_rubric_and_probe_corpus(runtime_job, tmp_path, monkeypatch):
    from contextlib import asynccontextmanager
    from pathlib import Path
    import asyncio
    import json
    from types import SimpleNamespace as Args
    from naiyue_rag.validation import evaluation_pair as pair
    from naiyue_rag.validation.evaluation_review import prepare_review
    from naiyue_rag.validation.evaluation_stages import run_stages
    from naiyue_rag.validation.curation_publish import export
    from naiyue_rag.validation.curation_review import annotate, review
    from naiyue_rag.validation.curation_scan import scan
    from naiyue_rag.trace.writer import TraceWriter, payload

    from naiyue_rag.validation.evaluation_inputs import EvaluationError
    from naiyue_rag.validation.curation_scan import read_json as read

    with monkeypatch.context() as local:
        test_scan_freezes_archive_and_recovers_batch(runtime_job, tmp_path, local)
    runtime, _, settings = runtime_job
    v1, v2 = tmp_path / "version", tmp_path / "version2"
    first_corpus = next((v1 / "corpora").iterdir()).name
    # Repeat with exported task and a fixed model
    from langchain_core.language_models import BaseChatModel
    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration,ChatResult
    class Chat(BaseChatModel):
        @property
        def _llm_type(self):
            return "fixture"

        def bind_tools(self, *args, **kwargs):
            return self

        def _generate(self, *args, **kwargs):
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content="确定"))])

    @asynccontextmanager
    async def model(*args):
        yield Chat()

    monkeypatch.setattr(pair, "model_session", model)
    dest = tmp_path / "pair-with-real-input"
    assert pair.run_pair(settings, v1 / "scenarios.json", "task1",
                         v1 / "corpora" / first_corpus / "corpus.json", "local-fixture", dest) == 0
    blind = tmp_path / "blind-with-v2-rubric"
    with pytest.raises(EvaluationError, match="curation_rubric_version_mismatch"):
        prepare_review([dest], v2 / "rubric.jsonl", blind)
    assert prepare_review([dest], v1 / "rubric.jsonl", blind) == 0

    (Path(settings.knowledge_base_root) / "second.md").write_text("# second corpus\n")
    second = runtime.ingest(expected_revision=1)["active"]
    second_corpus = second["version"]["bundle_id"]

    async def record():
        async with TraceWriter(settings.trace.path_at(settings.data_root), settings.trace) as writer:
            task = writer.start("task-new-corpus", "第二个库的要求", "新附件")
            task.observe("snapshot", payloads=(payload("snapshot", dict(bundle_id=second_corpus, revision=2)),))
            assert await task.finish("completed", {"answer": "第二个库的回答"}) == "complete"

    asyncio.run(record())
    batch = tmp_path / "second-batch"
    assert scan(Args(output=batch, task_id=["task-new-corpus"], start=None, end=None, seed=None,
                     normal=None, interesting=None, resume=False, archive=None), settings) == 0
    candidate = read(batch / "candidates/task-new-corpus.json")
    proposal = dict(
        proposal_id="P3", kind="business_task", origin="observed", family="secondfam",
        evidence_refs=[candidate["evidence"][0]["id"]], draft=dict(id="task2"),
        rubric=dict(units=[dict(id="u", criterion="判断附件", basis="attachment", refs=["ref"])],
                    source_refs={"ref": dict(role="attachment", path="input.md", lines=[1, 1])}),
    )
    draft = tmp_path / "draft2.json"
    draft.write_text(json.dumps(proposal))
    assert annotate(Args(batch=batch, candidate="task-new-corpus", draft=draft, config=None, model=None)) == 0
    revision = read(batch / "proposals/P3.json")["revision_digest"]
    assert review(Args(batch=batch, proposal="P3", revision=revision, decision="accept",
                       reviewer="tester", reason=None, target=None)) == 0
    v3 = tmp_path / "version3"
    assert export(Args(batch=batch, output=v3, previous=v1)) == 0
    assert first_corpus != second_corpus
    out = tmp_path / "cross-corpus"
    with pytest.raises(EvaluationError, match="evaluation_corpus_mismatch"):
        run_stages(settings, v3 / "probes" / first_corpus / "linked/questions.jsonl",
                   v3 / "corpora" / second_corpus / "corpus.json", out)
    assert not out.exists()
