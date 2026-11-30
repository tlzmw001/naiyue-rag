import json

import pytest

from naiyue_rag.agent.mcp import _answer
from naiyue_rag.agent.sources import select_sources
from naiyue_rag.serving.git_sync import GitSync


@pytest.mark.parametrize(("suffix", "paths", "status"), [
    ('\nSOURCES: ["L2/B.md","L2/A.md","L2/B.md","unknown.md"]', ["L2/B.md", "L2/A.md"], "unknown_path"),
    ('\nSOURCES: []', [], "ok"),
    ('\nSOURCES: ["L2/A.md", 2]', [], "invalid"),
    ("", [], "missing"),
])
def test_model_selects_only_observed_paths(suffix, paths, status):
    by_path = {"L2/A.md": "同名", "L2/B.md": "同名", "L1/C.md": "未采用"}
    answer, selected, outcome = select_sources("最终答复" + suffix, by_path)
    assert (answer, outcome) == ("最终答复", status)
    assert selected == [{"title": by_path[path], "source_path": path} for path in paths]


def test_mcp_projects_only_selected_documents_with_confirmed_repo_paths(tmp_path):
    sync = GitSync(tmp_path, None, None, identity="test")
    with sync.store.transaction() as db:
        sync.store.put(db, "baseline", dict(
            active={"revision": 7, "bundle_id": "bundle"}, manifest={"L2/B.md": "oid"},
            source_directory="knowledge",
        ))
    result = dict(task_id="task", revision=7, bundle_id="bundle", answer="结论",
                  selected_sources=[{"title": "同名", "source_path": "L2/B.md"},
                                    {"title": "同名", "source_path": "L2/A.md"}],
                  sources=[{"source_path": "L1/C.md", "source_sha256": "fingerprint"}])
    paths = sync.repository_paths(7, "bundle", ["L2/B.md", "L2/A.md"])
    wire = _answer(result, "request", "pending", paths).structured_content
    assert wire["sources"] == [{"title": "同名", "path": "knowledge/L2/B.md"}, {"title": "同名"}]
    assert wire["source_count"] == 2 and not wire["sources_truncated"]
    assert "fingerprint" not in json.dumps(wire)
    assert sync.repository_paths(7, "other_bundle", ["L2/B.md"]) == {}
    with sync.store.transaction() as db:
        baseline = sync.store.get(db, "baseline")
        del baseline["source_directory"]
        sync.store.put(db, "baseline", baseline)
    assert sync.repository_paths(7, "bundle", ["L2/B.md"]) == {}


def test_agent_selects_sources_on_budgeted_final_round(tmp_path):
    import asyncio

    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
    from langchain_core.outputs import ChatGeneration, ChatResult

    from naiyue_rag.agent import KnowledgeAgentService
    from naiyue_rag.core.trace_settings import TraceSettings
    from naiyue_rag.storage.trace_store import TraceReader
    from naiyue_rag.trace.writer import TraceWriter
    from test_knowledge_agent_loop import Chat

    def document(letter):
        return dict(document_id=letter, source_path=f"L2/{letter}.md", source_sha256="digest")

    class Corpus:
        async def snapshot(self, **kwargs):
            return {"revision": 1, "bundle_id": "bundle"}

        async def search_knowledge(self, **kwargs):
            return {"evidence": [
                dict(document(letter), body_span={}, chunk_id=f"chunk-{letter}", contexts=[
                    {"context_kind": "document_title", "text": f"# 需求 {letter}"},
                ]) for letter in "ABC"
            ]}

        async def read_document(self, **kwargs):
            return dict(document("A"), title="需求 A", text="原文", span={"line_start": 1})

    class SelectingChat(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if isinstance(messages[-1], HumanMessage):
                reply = AIMessage(content="", tool_calls=[
                    dict(name="search_knowledge", args={"query": "需求"}, id="search", type="tool_call"),
                ])
            elif isinstance(messages[-1], ToolMessage) and messages[-1].tool_call_id == "search":
                reply = AIMessage(content="", tool_calls=[
                    dict(name="read_document", args={"document_id": "A"}, id="read", type="tool_call"),
                ])
            else:
                assert messages[-1].tool_call_id == "read"
                assert "工具预算已结束" in messages[0].content
                assert 'SOURCES: []' in messages[0].content
                reply = AIMessage(content='最终回答\nSOURCES: ["L2/B.md", "L2/A.md", "L2/A.md"]')
            return ChatResult(generations=[ChatGeneration(message=reply)])

    trace_path = tmp_path / "trace.sqlite3"

    async def run():
        async with TraceWriter(trace_path, TraceSettings()) as writer:
            service = KnowledgeAgentService(SelectingChat(), Corpus(), model_calls=3, trace_writer=writer)
            result = await service.investigate("有哪些关联需求")
        assert result["answer"] == "最终回答"
        assert result["source_selection_status"] == "ok"
        assert [item["source_path"] for item in result["sources"]] == [
            "L2/A.md", "L2/B.md", "L2/C.md", "L2/A.md",
        ]
        wire = _answer(result, "request", "pending").structured_content
        assert wire["sources"] == [{"title": "需求 B"}, {"title": "需求 A"}]
        assert len(result["rounds"]) == 3
        return result["task_id"]

    task_id = asyncio.run(run())
    reader = TraceReader(trace_path)
    terminal = reader.read_task(task_id)["events"][-1]
    archive = json.loads(reader.read_payload(task_id, terminal["refs"][0]))
    assert archive["source_selection_status"] == "ok"
    assert [item["source_path"] for item in archive["selected_sources"]] == ["L2/B.md", "L2/A.md"]
    assert [item["source_path"] for item in archive["sources"]] == ["L2/A.md", "L2/B.md", "L2/C.md", "L2/A.md"]


def test_related_origin_and_neighbor_are_selectable():
    from naiyue_rag.agent.sources import remember_titles

    titles = {}
    remember_titles(titles, "related_documents", {
        "source_path": "A.md", "title": "起点",
        "items": [{"source_path": "B.md", "title": "邻居"}],
    })
    _, selected, status = select_sources('结论\nSOURCES: ["A.md", "B.md"]', titles)
    assert status == "ok"
    assert selected == [{"source_path": "A.md", "title": "起点"}, {"source_path": "B.md", "title": "邻居"}]


def test_document_metadata_is_reused_within_version():
    from types import SimpleNamespace
    from unittest.mock import Mock

    from naiyue_rag.serving.knowledge_access import _document_metadata
    from naiyue_rag.storage.query_cache import QueryResourceCache, bind_query_resources

    manager = SimpleNamespace(settings=Mock())
    chunks = iter([SimpleNamespace(source_ref="a", metadata={"document_info": {"title": {"value": "标题"}}})])
    cache = QueryResourceCache()
    with bind_query_resources(cache, manager, None):
        first = _document_metadata("bundle-1", chunks)
        assert first["a"]["document_info"]["title"]["value"] == "标题"
        assert _document_metadata("bundle-1", chunks) is first
        assert _document_metadata("bundle-2", chunks) == {}


def test_paired_arms_use_same_answer_budget_and_trusted_seed(tmp_path, monkeypatch):
    import asyncio
    from contextlib import asynccontextmanager, nullcontext
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from langchain_core.messages import AIMessage
    from langchain_core.outputs import ChatGeneration, ChatResult
    from naiyue_rag.validation import evaluation_pair as pair
    from test_knowledge_agent_loop import Chat

    class Model(Chat):
        def _generate(self, *args, **kwargs):
            return ChatResult(generations=[ChatGeneration(message=AIMessage(
                content='结论\nSOURCES: ["A.md", "attachment.md"]',
            ))])

    @asynccontextmanager
    async def model(*args):
        yield Model()

    active = {"revision": 1}
    settings = SimpleNamespace(
        agent=SimpleNamespace(parameters=lambda seconds: dict(
            timeout_seconds=seconds, max_input_bytes=65536, max_answer_bytes=6,
        ), timeout_seconds=None),
        retrieval=SimpleNamespace(request_timeout_seconds=10), trace=SimpleNamespace(enabled=False), storage=None,
    )
    evidence = {"status": "retrieved", "evidence": [{"source_path": "A.md", "body": "原文"}], "omitted": []}
    monkeypatch.setattr(pair, "RetrievalService", lambda _: nullcontext(SimpleNamespace(registry=None)))
    monkeypatch.setattr(pair, "LocalKnowledgeAccess", lambda *a, **k: SimpleNamespace(
        snapshot=AsyncMock(return_value=active),
    ))
    monkeypatch.setattr(pair, "model_session", model)
    monkeypatch.setattr(pair, "IndexCatalog", lambda _: SimpleNamespace(
        read=lambda: SimpleNamespace(to_dict=lambda: active),
    ))
    monkeypatch.setattr(pair, "attachment_text", lambda *a: '{"source_path":"attachment.md"}')
    monkeypatch.setattr(pair, "search", AsyncMock(return_value=(evidence, {})))
    assert asyncio.run(pair.paired(settings, tmp_path, {}, active, {"id": "t", "query": "问题"},
                                   "model", None, None, tmp_path, {"configuration": {}, "run_id": "r"})) == 0
    for arm in ("single", "multi"):
        result = json.loads((tmp_path / f"{arm}.json").read_text())
        assert result["answer"] == "结论"
        assert result["selected_sources"] == [{"title": "A", "source_path": "A.md"}]
        assert result["source_selection_status"] == "unknown_path"


def test_mcp_source_lookup_respects_deadline_and_sqlite_contention(tmp_path, monkeypatch):
    import asyncio
    import sqlite3
    from contextlib import asynccontextmanager, closing
    from threading import Event
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from naiyue_rag.agent.mcp import create_mcp_app
    from test_knowledge_mcp import TOKEN, connect, serve

    sync = GitSync(tmp_path, None, None, identity="test")
    started = Event()
    release = Event()
    actual_lookup = sync.repository_paths

    def slow_lookup(*args):
        started.set()
        release.wait(5)
        return {"A.md": "docs/A.md"}

    class Agent:
        def submit(self, question, *, timeout_seconds, **kwargs):
            return SimpleNamespace(
                task_id="task", deadline=asyncio.get_running_loop().time() + timeout_seconds,
                result=AsyncMock(return_value=dict(
                    task_id="task", revision=1, answer="结论",
                    selected_sources=[{"title": "A", "source_path": "A.md"}],
                )),
            )

    @asynccontextmanager
    async def host():
        yield Agent(), "disabled", sync

    async def request(client, timeout):
        result = await asyncio.wait_for(client.call_tool(
            "investigate_knowledge", {"question": "问题", "timeout_seconds": timeout},
        ), timeout=1)
        assert not result.is_error
        assert result.structured_content["sources"] == [{"title": "A"}]

    async def run():
        app = create_mcp_app(host, token=TOKEN, max_request_bytes=65536)
        async with serve(app) as url, connect(url) as client:
            with closing(sqlite3.connect(sync.store.path)) as db:
                db.execute("BEGIN EXCLUSIVE")
                await request(client, 3)
            monkeypatch.setattr(sync, "repository_paths", slow_lookup)
            try:
                await request(client, 0.3)
                assert started.is_set()
            finally:
                release.set()
                monkeypatch.setattr(sync, "repository_paths", actual_lookup)

    asyncio.run(run())
