"""Shared document tools use the verified snapshot, never query embeddings."""

import asyncio
import pytest
from test_application_runtime import runtime_job, native_query, safe_ambient, offline
from naiyue_rag.serving import RetrievalService
from naiyue_rag.serving.knowledge_access import LocalKnowledgeAccess
from naiyue_rag.core.errors import StorageError, QueryJobError


def test_read_tools_share_version_and_skip_encoding(runtime_job, monkeypatch):
    _, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)
        access = LocalKnowledgeAccess(service)

        async def run():
            from naiyue_rag.encoding import OpenAICompatibleEmbedding

            def forbidden(*args, **kwargs):
                pytest.fail("document access called embedding or parsed warm corpus")

            monkeypatch.setattr(OpenAICompatibleEmbedding, "embed", forbidden)
            snapshot = await access.snapshot()
            assert snapshot["revision"] == 1
            import naiyue_rag.storage.artifact_bundle_v2 as bundle

            monkeypatch.setattr(bundle, "prepare_knowledge_base", forbidden)
            docs = await access.find_documents(expected_revision=1)
            doc = docs["items"][0]["document_id"]
            outline = await access.read_document(doc, expected_revision=1)
            assert outline["line_count"] >= 1
            lines = await access.read_document(doc, expected_revision=1, start_line=1, end_line=1)
            assert lines["text"] and lines["source_sha256"] == docs["items"][0]["source_sha256"]
            links = await access.related_documents(doc, expected_revision=1)
            assert isinstance(links["items"], list)
            with pytest.raises(QueryJobError, match="query_invalid_scope"):
                await access.read_document(doc, expected_revision=1, exclude_document_ids=[doc])
            with pytest.raises(StorageError, match="catalog_revision_conflict"):
                await access.read_document(doc, expected_revision=0)

        asyncio.run(run())


def test_document_pages_bind_bundle_and_fit_byte_budget():
    from naiyue_rag.serving.knowledge_access import DocumentRead

    read = DocumentRead("find", None, 1, None, (), "", "both", None, None, None, 20, None)
    from dataclasses import replace

    items = [{"name": "中" * 45}, {"name": "文" * 45}, {"name": "字" * 45}]
    header = {"revision": 1, "bundle_id": "first"}
    page = read.page(items, header, 340)
    assert page["items"] == items[:1]
    second = replace(read, cursor=page["next_cursor"])
    assert second.page(items, header, 340)["items"] == items[1:2]
    with pytest.raises(QueryJobError, match="query_invalid_request"):
        second.page(items, dict(header, bundle_id="second"), 340)
    with pytest.raises(StorageError, match="document_limit_exceeded"):
        read.page(items, header, 30)


def test_navigation_observes_activation_and_exact_visible_edges(runtime_job):
    _, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        access = LocalKnowledgeAccess(service)

        async def run():
            assert (await access.find_documents(expected_revision=0))["items"] == []
            assert (await access.snapshot())["revision"] == 0
            service.ingest(expected_revision=0)
            result = await access.search_knowledge("feature_x", expected_revision=1)
            assert result["evidence"]
            first = await access.find_documents(expected_revision=1, page_size=1)
            second = await access.find_documents(
                expected_revision=1, cursor=first["next_cursor"], page_size=1
            )
            last = await access.find_documents(
                expected_revision=1, cursor=second["next_cursor"], page_size=1
            )
            assert last["next_cursor"] is None
            ids = {
                page["items"][0]["source_path"]: page["items"][0]["document_id"]
                for page in (first, second, last)
            }
            case = (await access.find_documents("测试用例", expected_revision=1))["items"][0]
            assert case["role"]["kind"] == "test_cases"
            assert case["declared_level"]["value"] == "L2"
            doc = ids["L1_Module.md"]
            outgoing = await access.related_documents(doc, expected_revision=1, direction="out")
            assert any(edge["neighbor_path"] == "L2_A.md" for edge in outgoing["items"])
            hidden = await access.related_documents(doc, expected_revision=1, scope_document_ids=[doc])
            assert hidden["items"] == []
            service.remove(ids["L2_A.md"], expected_revision=1)
            with pytest.raises(StorageError, match="catalog_revision_conflict"):
                await access.read_document(doc, expected_revision=1)

        asyncio.run(run())


@pytest.mark.parametrize("range_args", [{}, {"start_line": 5, "end_line": 5}])
def test_chat_wire_finds_history_then_reads_original_lines(runtime_job, range_args):
    import httpx
    import json
    from naiyue_rag.agent import KnowledgeAgentService
    from naiyue_rag.agent.model import open_agent_model

    _, _, cfg = runtime_job
    seen = []

    def reply(request):
        body = json.loads(request.content)
        messages = body["messages"]
        seen.append(body)
        if len(seen) == 1:
            action, args = "find_documents", {"term": "L2_A.md"}
        else:
            result = json.loads(messages[-1]["content"])
            assert messages[-1]["role"] == "tool"
            if len(seen) == 2:
                assert result["items"][0]["source_path"] == "L2_A.md"
                action = "read_document"
                args = dict(document_id=result["items"][0]["document_id"], **range_args)
            else:
                assert "threshold=0.5" in result["text"]
                action = None
        message = dict(role="assistant", content="L2_A.md 第 5 行给出 threshold=0.5。")
        if action:
            message.update(
                content=None,
                tool_calls=[
                    dict(
                        id=f"call-{len(seen)}",
                        type="function",
                        function=dict(name=action, arguments=json.dumps(args)),
                    )
                ],
            )
        return httpx.Response(
            200,
            json=dict(
                id="chat",
                object="chat.completion",
                created=1,
                model="fixture",
                choices=[dict(index=0, finish_reason="tool_calls" if action else "stop", message=message)],
            ),
        )

    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)

        async def run():
            async with open_agent_model(
                service.registry, "reranker", transport=httpx.MockTransport(reply)
            ) as model:
                agent = KnowledgeAgentService(model, LocalKnowledgeAccess(service))
                answer = await agent.investigate("历史需求的阈值是多少？", expected_revision=1)
                assert "threshold=0.5" in answer["answer"]
                assert [c["call_id"] for c in answer["calls"]] == ["call-1", "call-2"]
                assert len(seen) == 3

        asyncio.run(run())


def test_thirty_overlapping_version_reads_enter_without_scheduler_overload(runtime_job):
    _, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        access = LocalKnowledgeAccess(service)

        async def run():
            versions = await asyncio.gather(*(access.snapshot(timeout_seconds=15) for _ in range(30)))
            assert all(v["revision"] == 0 for v in versions)

        asyncio.run(run())


def test_one_oversize_line_is_reported_and_never_truncated(runtime_job):
    from dataclasses import replace

    _, _, cfg = runtime_job
    cfg = replace(cfg, evidence=replace(cfg.evidence, max_context_characters=2))
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)
        access = LocalKnowledgeAccess(service)

        async def run():
            items = (await access.find_documents("L2_A.md", expected_revision=1))["items"]
            with pytest.raises(StorageError, match="document_limit_exceeded"):
                await access.read_document(
                    items[0]["document_id"], expected_revision=1, start_line=5, end_line=5
                )
            with pytest.raises(QueryJobError, match="query_invalid_scope"):
                await access.snapshot(scope_document_ids=["INVALID"])

        asyncio.run(run())


def test_sixty_searches_share_real_retrieval_slots(runtime_job):
    _, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)
        access = LocalKnowledgeAccess(service)

        async def run():
            results = await asyncio.gather(
                *(
                    access.search_knowledge("feature_x threshold", expected_revision=1, timeout_seconds=90)
                    for _ in range(60)
                )
            )
            assert len(results) == 60 and all(r["evidence"] for r in results)
            assert all(r["active"]["revision"] == 1 for r in results)
            assert service.status()["executing"] == 0

        asyncio.run(run())


def test_candidate_observation_is_from_same_search_and_keeps_schema2(runtime_job):
    _, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)

        async def run():
            access = LocalKnowledgeAccess(service, capture_candidates=True)
            observed = await access.search_knowledge("feature_x", expected_revision=1)
            stages = observed["candidate_trace"]
            assert stages["trace_id"] == observed["observations"]["retrieval"]["trace_id"]
            assert stages["final"] == [item["chunk_id"] for item in observed["evidence"]]
            assert stages["dense"] and stages["sparse"] and stages["fusion"] and stages["rerank"]
            assert all(uid in stages["sources"] for uid in stages["dense"] + stages["sparse"])
            plain = service.query("feature_x", expected_revision=1)
            assert plain["schema_version"] == 2 and "candidate_trace" not in plain

        asyncio.run(run())


def test_old_caller_revision_does_not_evict_the_healthy_active_version(runtime_job, monkeypatch):
    _, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)
        access = LocalKnowledgeAccess(service)

        async def run():
            assert (await access.snapshot())["revision"] == 1
            with pytest.raises(StorageError, match="catalog_revision_conflict"):
                await access.snapshot(expected_revision=0)

            def fail(*args, **kwargs):
                pytest.fail("Old client revision forced a healthy catalog to be audited again")

            monkeypatch.setattr(service._engine._resources, "_create", fail)
            assert (await access.snapshot())["revision"] == 1

        asyncio.run(run())


def test_request_cannot_change_cached_metadata_for_other_readers(runtime_job):
    _, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)
        access = LocalKnowledgeAccess(service)

        async def run():
            first = await access.find_documents("测试用例", expected_revision=1)
            first["items"][0]["role"]["kind"] = "changed-by-caller"
            second = await access.find_documents("测试用例", expected_revision=1)
            assert second["items"][0]["role"]["kind"] == "test_cases"

        asyncio.run(run())


def test_agent_style_body_pages_and_explicit_outline(runtime_job):
    _, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)
        access = LocalKnowledgeAccess(service)

        async def run():
            doc = (await access.find_documents("L2_A.md", expected_revision=1))["items"][0]["document_id"]
            first = await access.read_document(doc, expected_revision=1, mode="body")
            assert "threshold=0.5" in first["text"]
            page = await access.read_document(doc, expected_revision=1, mode="body", offset=3, limit=1)
            assert page["span"]["line_start"] == page["span"]["line_end"] == 3
            assert page["next_line"] == 4
            assert (await access.read_document(doc, expected_revision=1, mode="outline"))["items"]
            with pytest.raises(QueryJobError, match="query_invalid_request"):
                await access.read_document(doc, expected_revision=1, mode="outline", offset=1)

        asyncio.run(run())


def test_all_four_tool_receipts_supply_the_next_document_id(runtime_job):
    """Start from a title, search its text, follow an outgoing edge, read that neighbor."""
    import json
    from langchain_core.messages import AIMessage, ToolMessage
    from langchain_core.outputs import ChatGeneration, ChatResult
    from test_knowledge_agent_loop import Chat
    from naiyue_rag.agent import KnowledgeAgentService

    class Navigator(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            receipts = [msg for msg in messages if isinstance(msg, ToolMessage)]
            data = json.loads(receipts[-1].content) if receipts else None
            if not receipts:
                name, args = "find_documents", {"term": "L1_Module.md"}
            elif len(receipts) == 1:
                doc_id = data["items"][0]["document_id"]
                name, args = "search_knowledge", {"query": "feature_x", "documents": [doc_id]}
            elif len(receipts) == 2:
                name, args = (
                    "related_documents",
                    {"document_id": data["evidence"][0]["document_id"], "direction": "out"},
                )
            elif len(receipts) == 3:
                edge = next(e for e in data["items"] if e["neighbor_path"] == "L2_A.md")
                assert edge["document_id"] == edge["to_document_id"]
                assert edge["source_sha256"]
                name, args = "read_document", {"document_id": edge["document_id"]}
            else:
                assert data["source_path"] == "L2_A.md" and "threshold=0.5" in data["text"]
                return ChatResult(
                    generations=[ChatGeneration(message=AIMessage(content="已读到关联需求。"))]
                )
            msg = AIMessage(content="", tool_calls=[dict(name=name, args=args, id=name, type="tool_call")])
            return ChatResult(generations=[ChatGeneration(message=msg)])

    _, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)
        agent = KnowledgeAgentService(Navigator(), LocalKnowledgeAccess(service))
        result = asyncio.run(agent.investigate("查模块对应的需求"))
        assert [c["tool"] for c in result["calls"]] == [
            "find_documents",
            "search_knowledge",
            "related_documents",
            "read_document",
        ]


@pytest.mark.parametrize(
    "name,args,expected",
    [
        ("find_documents", {"cursor": "invalid-cursor"}, "query_invalid_request"),
        (
            "related_documents",
            {"document_id": "doc-" + "0" * 64, "direction": "down"},
            "query_invalid_request",
        ),
        (
            "related_documents",
            {"document_id": "doc-" + "0" * 64, "relation_type": "parent"},
            "query_invalid_request",
        ),
        ("read_document", {"document_id": "doc-" + "0" * 64}, "query_invalid_scope"),
        ("read_document", {"document_id": "doc-" + "0" * 64, "start_line": 3}, "query_invalid_request"),
        ("search_knowledge", {"query": ""}, "query_invalid_request"),
        pytest.param("search_knowledge", {"query": "文" * 1500}, "encoding_input_limit", id="oversized_query"),
    ],
)
def test_model_receives_correctable_tool_errors(runtime_job, name, args, expected):
    import json
    from langchain_core.messages import AIMessage, ToolMessage
    from langchain_core.outputs import ChatGeneration, ChatResult
    from test_knowledge_agent_loop import Chat
    from naiyue_rag.agent import KnowledgeAgentService

    class CheckReceipt(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            last = messages[-1]
            if isinstance(last, ToolMessage):
                assert last.status == "error"
                assert json.loads(last.content)["code"] == expected
                msg = AIMessage(content="已收到工具回执。")
            else:
                msg = AIMessage(
                    content="", tool_calls=[dict(name=name, args=args, id="call", type="tool_call")]
                )
            return ChatResult(generations=[ChatGeneration(message=msg)])

    _, _, cfg = runtime_job
    with RetrievalService(cfg) as service:
        agent = KnowledgeAgentService(CheckReceipt(), LocalKnowledgeAccess(service))
        result = asyncio.run(agent.investigate("核对错误处理"))
        assert result["run_status"] == "completed"


@pytest.mark.parametrize("sparse_fails", [False, True])
def test_sqlite_records_native_search_stages(runtime_job, tmp_path, monkeypatch, sparse_fails):
    from naiyue_rag.agent.trace_observation import retrieval_observer
    from naiyue_rag.core.candidate_trace import stage_observer
    from naiyue_rag.core.trace_settings import TraceSettings
    from naiyue_rag.storage.trace_store import TraceReader
    from naiyue_rag.trace.writer import TraceWriter

    _, _, cfg = runtime_job
    path = tmp_path / "trace" / "trace.sqlite3"

    async def record(service):
        access = LocalKnowledgeAccess(service)
        async with TraceWriter(path, TraceSettings()) as writer:
            task = writer.start("t", "test", "")
            tool = task.observe("tool_request")
            token = stage_observer.set(retrieval_observer(task, tool))
            try:
                if sparse_fails:
                    with pytest.raises(QueryJobError, match="query_invalid_request"):
                        await access.search_knowledge("feature_x threshold", expected_revision=1)
                    result = None
                else:
                    result = await access.search_knowledge("feature_x threshold", expected_revision=1)
            finally:
                stage_observer.reset(token)
            assert await task.finish("failed" if sparse_fails else "completed", result) == "complete"
            return result

    if sparse_fails:
        from naiyue_rag.query.sparse_retriever import SparseRetriever

        def fail(*args):
            raise QueryJobError("sparse", "query_invalid_request")

        monkeypatch.setattr(SparseRetriever, "retrieve", fail)
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)
        result = asyncio.run(record(service))
    reader = TraceReader(path)
    events = {event["kind"]: event for event in reader.read_task("t")["events"]}
    assert {"search_start", "query_prepared", "dense", "sparse"} <= events.keys()
    assert events["dense"]["parent_id"] == events["search_start"]["event_id"]
    dense = reader.read_stage("t", events["dense"]["event_id"])
    assert dense["items"]
    if sparse_fails:
        assert events["sparse"]["state"] == "failed"
        assert events["query_end"]["state"] == "failed"
        assert "fusion" not in events and "final" not in events
    else:
        assert {"fusion", "rerank_input", "rerank_scores", "rerank_output", "final"} <= events.keys()
        final = reader.read_stage("t", events["final"]["event_id"])
        assert final["items"]
        assert [row["chunk_id"] for row in final["items"]] == [row["chunk_id"] for row in result["evidence"]]
        import json
        saved_result = reader.read_payload("t", next(ref for ref in events["final"]["refs"]
                                                     if ref["role"] == "stage_output"))
        assert json.loads(saved_result) == {key: result[key] for key in ("status", "evidence", "omitted")}
        passages = [ref for ref in events["rerank_input"]["refs"] if ref["role"] == "passage"]
        assert passages and b"threshold" in b" ".join(reader.read_payload("t", ref) for ref in passages)


@pytest.mark.parametrize("enabled", [True, False])
def test_agent_cli_host_wires_config_to_offline_archive(runtime_job, monkeypatch, enabled):
    from argparse import Namespace
    from contextlib import asynccontextmanager
    from dataclasses import replace
    from pathlib import Path
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from naiyue_rag.agent import __main__ as host
    from naiyue_rag.storage.trace_store import TraceReader

    _, _, cfg = runtime_job
    cfg = replace(cfg, trace=replace(cfg.trace, enabled=enabled))
    monkeypatch.setattr(host, "load_application_settings", lambda _: cfg)

    class Model(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    @asynccontextmanager
    async def chat(*args):
        yield Model(responses=[AIMessage(content="TC-05 host fixture")])

    monkeypatch.setattr(host, "open_agent_model", chat)
    args = Namespace(config=Path(cfg.config_path), model="reranker", candidate_trace=False,
                     attachment=None, question="TC-05", revision=None, timeout=None)
    from threading import Event
    from naiyue_rag.storage.trace_store import TraceStore

    entered = Event()
    unblock = Event()
    append = TraceStore.append

    def gated(store, task_id, event, **kwargs):
        if event[2] == "task_finish":
            entered.set()
            assert unblock.wait(10)
        return append(store, task_id, event, **kwargs)

    monkeypatch.setattr(TraceStore, "append", gated)

    async def run():
        printed = asyncio.get_running_loop().create_future()
        cli = asyncio.create_task(host.investigate(args, emit=printed.set_result))
        try:
            if enabled:
                assert await asyncio.to_thread(entered.wait, 10)
                delivered = await asyncio.wait_for(printed, 5)
                assert delivered["archive_status"] == "pending"
                assert not cli.done()
        finally:
            unblock.set()
        result = await cli
        assert printed.result() == result
        return result

    result = asyncio.run(run())
    path = cfg.trace.path_at(cfg.data_root)
    if enabled:
        assert result["archive_status"] == "pending"
        task = TraceReader(path).read_task(result["task_id"])
        assert task["archive_status"] == "complete"
        assert task["expires_us"] - task["finished_us"] == 604_800_000_000
        assert b"SYNTHETIC_" not in path.read_bytes()
    else:
        assert result["archive_status"] == "disabled"
        assert not path.exists()


def test_sixty_archived_searches_can_run_with_offline_readers(runtime_job, tmp_path):
    from naiyue_rag.agent.trace_observation import retrieval_observer
    from naiyue_rag.core.candidate_trace import stage_observer
    from naiyue_rag.core.trace_settings import TraceSettings
    from naiyue_rag.storage.trace_store import TraceReader
    from naiyue_rag.trace.writer import TraceWriter

    _, _, cfg = runtime_job
    path = tmp_path / "burst.sqlite3"
    reader = TraceReader(path)
    with RetrievalService(cfg) as service:
        service.ingest(expected_revision=0)

        async def run():
            access = LocalKnowledgeAccess(service)
            async with TraceWriter(path, TraceSettings()) as writer:
                async def search(task, index):
                    event = task.observe("tool_request", data={"sequence": index})
                    token = stage_observer.set(retrieval_observer(task, event))
                    try:
                        return await access.search_knowledge("feature_x threshold", expected_revision=1,
                                                             timeout_seconds=90)
                    finally:
                        stage_observer.reset(token)

                async def task(index):
                    recording = writer.start(f"task-{index}", "阈值", "")
                    results = await asyncio.gather(*(search(recording, n) for n in (1,2)))
                    assert all(result["evidence"] for result in results)
                    assert await recording.finish("completed", {"answer": str(index)}) == "complete"

                work = asyncio.gather(*(task(i) for i in range(30)))
                await asyncio.sleep(0)
                await asyncio.to_thread(reader.list_tasks)
                await work

        asyncio.run(run())
    tasks = reader.list_tasks()["items"]
    assert len(tasks) == 30
    traces = set()
    for task in tasks:
        events = reader.read_task(task["task_id"])["events"]
        finals = [e for e in events if e["kind"] == "final"]
        assert len(finals) == 2
        traces.update(e["data"]["retrieval_trace_id"] for e in finals)
    assert len(traces) == 60
