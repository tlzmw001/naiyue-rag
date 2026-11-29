"""Runs the real agent graph with a scripted chat transport and an isolated corpus."""

import asyncio
import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from naiyue_rag.agent import KnowledgeAgentService


class Chat(BaseChatModel):
    @property
    def _llm_type(self):
        return "scripted"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        if isinstance(messages[-1], HumanMessage):
            reply = AIMessage(
                content="",
                tool_calls=[
                    dict(name="search_knowledge", args={"query": "TC-05"}, id="search", type="tool_call")
                ],
            )
        elif isinstance(messages[-1], ToolMessage):
            assert "fixture evidence" in messages[-1].content
            reply = AIMessage(content="TC-05 fixture answer",
                              usage_metadata={"input_tokens": 11, "output_tokens": 2, "total_tokens": 13})
        else:
            raise AssertionError("unexpected model input")
        return ChatResult(generations=[ChatGeneration(message=reply)])


class Corpus:
    def __init__(self):
        self.arrived = 0
        self.all_entered = asyncio.Event()
        self.release = asyncio.Event()

    async def snapshot(self, **kwargs):
        return {"revision": 1}

    async def search_knowledge(self, query, **kwargs):
        assert query == "TC-05" and kwargs["expected_revision"] == 1
        self.arrived += 1
        first = self.arrived == 1
        if self.arrived == 30:
            self.all_entered.set()
        await self.all_entered.wait()
        if first:
            await self.release.wait()
        return {"evidence": ["fixture evidence"]}


def test_one_loop_thirty_tasks_and_independent_cancel():
    async def run():
        corpus = Corpus()
        service = KnowledgeAgentService(Chat(), corpus)
        first = asyncio.create_task(service.investigate("first"))
        while not corpus.arrived:
            await asyncio.sleep(0)
        others = await asyncio.gather(*(service.investigate(f"task {i}") for i in range(29)))
        assert len({row["task_id"] for row in others}) == 29
        assert all(row["answer"] == "TC-05 fixture answer" for row in others)
        assert not first.done()
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert (await service.investigate("next"))["revision"] == 1

    asyncio.run(asyncio.wait_for(run(), 30))


def test_model_adapter_uses_selected_registry_and_tool_wire(tmp_path):
    import json
    import httpx
    from naiyue_rag.agent.model import open_agent_model
    from naiyue_rag.core.model_registry import load_model_registry
    from test_model_registry import settings_at

    settings = settings_at(tmp_path)
    registry = load_model_registry(settings)
    selected = "reranker"  # The synthetic registry has one chat definition.
    seen = []

    def respond(request):
        seen.append(json.loads(request.content))
        assert request.headers["authorization"] == "Bearer SYNTHETIC_AGENT_KEY"
        return httpx.Response(
            200,
            json=dict(
                id="chat-1",
                object="chat.completion",
                created=1,
                model="fixture",
                choices=[
                    dict(
                        index=0,
                        finish_reason="tool_calls",
                        message=dict(
                            role="assistant",
                            content=None,
                            tool_calls=[
                                dict(
                                    id="read",
                                    type="function",
                                    function=dict(name="find_documents", arguments="{}"),
                                )
                            ],
                        ),
                    )
                ],
            ),
        )

    async def run():
        async with open_agent_model(
            registry,
            selected,
            environ={"SYNTHETIC_RERANK_KEY": "SYNTHETIC_AGENT_KEY"},
            transport=httpx.MockTransport(respond),
        ) as model:
            tool = dict(
                type="function",
                function=dict(
                    name="find_documents", description="list", parameters=dict(type="object", properties={})
                ),
            )
            reply = await model.bind_tools([tool]).ainvoke("查历史需求")
            assert reply.tool_calls[0]["name"] == "find_documents"
        assert seen[0]["tools"] == [tool]

    asyncio.run(run())


def test_parallel_tools_are_paired_and_budget_reserves_the_final_answer():
    import json

    class TwoQueries(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if isinstance(messages[-1], HumanMessage):
                calls = [
                    dict(name="search_knowledge", args={"query": key}, id=key, type="tool_call")
                    for key in ("模块 A", "模块 B")
                ]
                reply = AIMessage(content="", tool_calls=calls)
            else:
                returned = {
                    m.tool_call_id: json.loads(m.content)["evidence"]
                    for m in messages
                    if isinstance(m, ToolMessage)
                }
                assert returned == {"模块 A": ["模块 A"], "模块 B": ["模块 B"]}
                assert "请用已读依据回答" in messages[0].content
                reply = AIMessage(content="两个模块均有资料。")
            return ChatResult(generations=[ChatGeneration(message=reply)])

    class ParallelCorpus(Corpus):
        async def search_knowledge(self, query, **kwargs):
            self.arrived += 1
            if self.arrived == 2:
                self.all_entered.set()
            await self.all_entered.wait()
            return {"evidence": [query]}

    async def run():
        agent = KnowledgeAgentService(TwoQueries(), ParallelCorpus(), model_calls=2, tool_calls=2)
        result = await agent.investigate("涉及哪些模块？")
        assert len(result["rounds"]) == 2
        assert result["rounds"][0]["usage"] is None
        assert result["stop_reason"] == "answered"

    asyncio.run(asyncio.wait_for(run(), 15))


def test_submit_cancel_and_shutdown_are_scoped_to_the_service():
    class Blocked(Corpus):
        async def search_knowledge(self, query, **kwargs):
            self.arrived += 1
            self.all_entered.set()
            await self.release.wait()
            raise AssertionError("cancelled task continued")

    async def run():
        corpus = Blocked()
        agent = KnowledgeAgentService(Chat(), corpus, capacity=1)
        handle = agent.submit("first")
        await corpus.all_entered.wait()
        with pytest.raises(RuntimeError, match="agent_overloaded"):
            agent.submit("full")
        assert agent.cancel(handle.task_id)
        with pytest.raises(asyncio.CancelledError):
            await handle.result()
        fresh = agent.submit("second")
        assert fresh.task_id != handle.task_id
        await agent.aclose()
        with pytest.raises(asyncio.CancelledError):
            await fresh.result()
        with pytest.raises(RuntimeError, match="agent_closed"):
            agent.submit("after close")

    asyncio.run(asyncio.wait_for(run(), 15))


def test_expired_model_request_is_cancelled_and_new_task_can_start():
    class SlowSnapshot(Corpus):
        timed_out = False

        async def snapshot(self, **kwargs):
            if not self.timed_out:
                try:
                    await self.release.wait()
                finally:
                    self.timed_out = True
            return {"revision": 1}

        async def search_knowledge(self, *args, **kwargs):
            return {"evidence": ["fixture evidence"]}

    async def run():
        corpus = SlowSnapshot()
        agent = KnowledgeAgentService(Chat(), corpus, capacity=1)
        with pytest.raises(TimeoutError):
            await agent.investigate("slow", timeout_seconds=0.1)
        assert corpus.timed_out
        assert (await agent.investigate("retry"))["run_status"] == "completed"

    asyncio.run(run())


def test_model_can_correct_invalid_tool_args_and_report_empty_library():
    class Correcting(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            tool_messages = [m for m in messages if isinstance(m, ToolMessage)]
            if len(tool_messages) == 2:
                assert "empty" in tool_messages[-1].content
                reply = AIMessage(content="现有材料缺少阈值定义。")
            else:
                if tool_messages:
                    assert tool_messages[0].status == "error"
                args = {"query": "阈值"} if tool_messages else {}
                reply = AIMessage(
                    content="",
                    tool_calls=[
                        dict(
                            name="search_knowledge",
                            args=args,
                            id=f"try-{len(tool_messages)}",
                            type="tool_call",
                        )
                    ],
                )
            return ChatResult(generations=[ChatGeneration(message=reply)])

    class Empty(Corpus):
        async def search_knowledge(self, query, **kwargs):
            return {"status": "empty", "evidence": [], "omitted": []}

    result = asyncio.run(KnowledgeAgentService(Correcting(), Empty()).investigate("阈值是多少？"))
    assert "缺少" in result["answer"]
    assert len(result["rounds"]) == 3 and result["sources"] == []


def test_run_records_exact_prompt_and_skill_identity():
    import hashlib
    from importlib.resources import files

    class Instant(Corpus):
        async def search_knowledge(self, query, **kwargs):
            return {"evidence": ["fixture evidence"]}

    result = asyncio.run(KnowledgeAgentService(Chat(), Instant()).investigate("查来源"))
    package = files("naiyue_rag.agent")
    for key, name in (
        ("prompt_sha256", "knowledge.md"),
        ("skill_sha256", "skills/testing-knowledge/SKILL.md"),
    ):
        expected = hashlib.sha256(package.joinpath(name).read_text(encoding="utf-8").encode()).hexdigest()
        assert result[key] == expected


def test_model_receives_read_error_and_recovers_with_another_range():
    import json
    from naiyue_rag.core.errors import StorageError

    class ReadTwice(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            receipts = [m for m in messages if isinstance(m, ToolMessage)]
            if len(receipts) < 2:
                if receipts:
                    assert receipts[0].status == "error"
                    assert json.loads(receipts[0].content)["code"] == "document_limit_exceeded"
                line = len(receipts) + 1
                msg = AIMessage(
                    content="",
                    tool_calls=[
                        dict(
                            name="read_document",
                            args=dict(document_id="doc-" + "a" * 64, start_line=line, end_line=line),
                            id=f"read-{line}",
                            type="tool_call",
                        )
                    ],
                )
            else:
                assert "可读原文" in receipts[-1].content
                msg = AIMessage(content="第二行可读，第一行仍待核实。")
            return ChatResult(generations=[ChatGeneration(message=msg)])

    class Document(Corpus):
        async def read_document(self, document_id, start_line, **kwargs):
            if start_line == 1:
                raise StorageError("document_limit_exceeded")
            return {"text": "可读原文"}

    result = asyncio.run(KnowledgeAgentService(ReadTwice(), Document()).investigate("查原文"))
    assert [c["status"] for c in result["calls"]] == ["error", "completed"]


def test_unknown_argument_cannot_turn_document_lookup_into_full_listing():
    class WrongField(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            last = messages[-1]
            if isinstance(last, ToolMessage):
                assert last.status == "error" and "term" in last.content
                msg = AIMessage(content="已收到参数提示。")
            else:
                msg = AIMessage(
                    content="",
                    tool_calls=[
                        dict(name="find_documents", args={"name": "历史需求"}, id="find", type="tool_call")
                    ],
                )
            return ChatResult(generations=[ChatGeneration(message=msg)])

    asyncio.run(KnowledgeAgentService(WrongField(), Corpus()).investigate("查需求"))


def test_sqlite_replays_model_tool_and_cancel_before_start(tmp_path):
    from naiyue_rag.core.trace_settings import TraceSettings
    from naiyue_rag.storage.trace_store import TraceReader
    from naiyue_rag.trace.writer import TraceWriter

    path = tmp_path / "trace.sqlite3"

    async def run():
        corpus = Corpus()
        corpus.all_entered.set()
        corpus.release.set()
        async with TraceWriter(path, TraceSettings()) as writer:
            service = KnowledgeAgentService(Chat(), corpus, trace_writer=writer)
            result = await service.investigate("校准规则", attachment="附件")
            assert result["archive_status"] == "pending"
            handle = service.submit("取消这条")
            assert service.cancel(handle.task_id)
            with pytest.raises(asyncio.CancelledError):
                await handle.result()
            await service.aclose()
        return result["task_id"], handle.task_id

    task_id, cancelled = asyncio.run(run())
    reader = TraceReader(path)
    task = reader.read_task(task_id)
    assert task["archive_status"] == "complete"
    events = task["events"]
    assert [e["kind"] for e in events] == [
        "task_start", "snapshot", "model_request", "model_response", "tool_request",
        "tool_result", "model_request", "model_response", "task_finish",
    ]
    assert events[7]["data"]["usage"] == {"input_tokens": 11, "output_tokens": 2, "total_tokens": 13}
    assert events[3]["data"]["usage"] is None
    assert task["summary"]["model_calls"] == 2
    assert task["summary"]["tool_calls"] == 1
    tool = events[4]
    assert tool["parent_id"] == events[3]["event_id"]
    assert events[6]["data"]["tool_event_ids"] == [tool["event_id"]]
    assert {ref["role"] for event in events[2:8] for ref in event["refs"]} == {"arguments"}
    assert reader.read_payload(task_id, tool["refs"][0]) == b'{"query":"TC-05"}'
    assert any(reader.read_payload(task_id, ref) == "附件".encode()
               for ref in events[0]["refs"] if ref["role"] == "attachment")
    assert b"TC-05 fixture answer" in reader.read_payload(task_id, events[-1]["refs"][0])
    assert reader.read_task(cancelled)["run_status"] == "cancelled"


def test_one_trace_writer_handles_thirty_independent_agent_tasks(tmp_path):
    from naiyue_rag.core.trace_settings import TraceSettings
    from naiyue_rag.storage.trace_store import TraceReader
    from naiyue_rag.trace.writer import TraceWriter

    path = tmp_path / "trace.sqlite3"

    async def run():
        async with TraceWriter(path, TraceSettings()) as writer:
            corpus = Corpus()
            async with asyncio.timeout(30):
                service = KnowledgeAgentService(Chat(), corpus, trace_writer=writer)
                first = service.submit("first")
                while not corpus.arrived:
                    await asyncio.sleep(0)
                answers = await asyncio.gather(*(service.investigate(f"task {i}") for i in range(29)))
                assert all(item["archive_status"] == "pending" for item in answers)
                assert service.cancel(first.task_id)
                with pytest.raises(asyncio.CancelledError):
                    await first.result()
                await service.aclose()
        return first.task_id

    blocked_id = asyncio.run(run())
    reader = TraceReader(path)
    summaries = reader.list_tasks()["items"]
    assert len(summaries) == 30
    assert sum(task["run_status"] == "completed" for task in summaries) == 29
    assert all(task["archive_status"] == "complete" for task in summaries)
    task = reader.read_task(blocked_id)
    assert task["run_status"] == "cancelled"
    assert task["archive_status"] == "complete"


def test_answer_returns_while_trace_commit_is_blocked(tmp_path, monkeypatch):
    from threading import Event
    from naiyue_rag.core.trace_settings import TraceSettings
    from naiyue_rag.storage.trace_store import TraceReader, TraceStore
    from naiyue_rag.trace.writer import TraceWriter

    started = Event()
    release = Event()
    append = TraceStore.append

    def blocked(store, task_id, event, **options):
        if event[2] == "task_finish":
            started.set()
            assert release.wait(10), "test did not release trace commit"
        return append(store, task_id, event, **options)

    monkeypatch.setattr(TraceStore, "append", blocked)
    path = tmp_path / "trace.sqlite3"

    async def run():
        corpus = Corpus()
        corpus.all_entered.set()
        corpus.release.set()
        async with TraceWriter(path, TraceSettings()) as writer:
            service = KnowledgeAgentService(Chat(), corpus, trace_writer=writer)
            answer = asyncio.create_task(service.investigate("校准规则"))
            try:
                assert await asyncio.to_thread(started.wait, 10)
                result = await asyncio.wait_for(asyncio.shield(answer), 5)
                assert result["answer"] == "TC-05 fixture answer"
                assert result["archive_status"] == "pending"
                result["answer"] = "mutated by caller"
            finally:
                release.set()
                await service.aclose()
        return result["task_id"]

    task_id = asyncio.run(run())
    reader = TraceReader(path)
    task = reader.read_task(task_id)
    assert task["archive_status"] == "complete"
    terminal_ref = task["events"][-1]["refs"][0]
    assert b"TC-05 fixture answer" in reader.read_payload(task_id, terminal_ref)


@pytest.mark.parametrize(("args", "expected_state", "tool_state", "budget"), [
    ({"query": "校" * 800}, "over_limit", "ok", 2048),
    ({"query": "TC-05", "unsupported": float("inf")}, "unsupported", "failed", 2048),
    ({"query": "TC-05"}, "disabled", "ok", 0),
])
def test_trace_omits_large_or_invalid_tool_arguments_without_blocking_answer(
    tmp_path, args, expected_state, tool_state, budget,
):
    from naiyue_rag.core.trace_settings import TraceSettings
    from naiyue_rag.storage.trace_store import TraceReader
    from naiyue_rag.trace.writer import TraceWriter

    class Script(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if isinstance(messages[-1], HumanMessage):
                message = AIMessage(content="", tool_calls=[dict(
                    name="search_knowledge", args=args, id="step", type="tool_call",
                )])
            else:
                assert isinstance(messages[-1], ToolMessage)
                assert messages[-1].status == ("success" if tool_state == "ok" else "error")
                message = AIMessage(content="done")
            return ChatResult(generations=[ChatGeneration(message=message)])

    class Search(Corpus):
        async def search_knowledge(self, query, **kwargs):
            return {"evidence": ["fixture evidence"]}

    path = tmp_path / "trace.sqlite3"

    async def run():
        async with TraceWriter(path, TraceSettings(max_tool_argument_bytes=budget)) as writer:
            service = KnowledgeAgentService(Script(), Search(), trace_writer=writer)
            return await service.investigate("trace")

    response = asyncio.run(run())
    assert response["answer"] == "done"
    task = TraceReader(path).read_task(response["task_id"])
    assert task["archive_status"] == "complete"
    assert task["summary"]["model_calls"] == 2
    assert task["summary"]["tool_calls"] == 1
    request = next(item for item in task["events"] if item["kind"] == "tool_request")
    result = next(item for item in task["events"] if item["kind"] == "tool_result")
    assert request["data"]["arguments_status"] == expected_state
    assert not request["refs"]
    assert result["state"] == tool_state


def test_trace_snapshot_projection_failure_preserves_answer(tmp_path):
    from naiyue_rag.core.trace_settings import TraceSettings
    from naiyue_rag.storage.trace_store import TraceReader
    from naiyue_rag.trace.writer import TraceWriter

    path = tmp_path / "trace.sqlite3"

    async def run():
        corpus = Corpus()
        corpus.all_entered.set()
        corpus.release.set()
        async with TraceWriter(path, TraceSettings()) as writer:
            service = KnowledgeAgentService(Chat(), corpus, trace_writer=writer,
                                            trace_configuration={"invalid": object()})
            return await service.investigate("check")

    result = asyncio.run(run())
    assert result["answer"] == "TC-05 fixture answer"
    task = TraceReader(path).read_task(result["task_id"])
    assert task["revision"] == 1
    assert task["archive_status"] == "partial"
    assert ["snapshot", "TypeError"] in task["summary"]["missing"]


def test_tool_batch_over_budget_returns_paired_error_and_finishes():
    import json

    class Batch(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if isinstance(messages[-1], HumanMessage):
                reply = AIMessage(content="", tool_calls=[
                    dict(name="search_knowledge", args={"query": name}, id=name, type="tool_call")
                    for name in ("first", "excess")
                ])
            else:
                receipts = {m.tool_call_id: m for m in messages if isinstance(m, ToolMessage)}
                assert json.loads(receipts["first"].content)["evidence"] == ["fixture evidence"]
                assert receipts["excess"].status == "error"
                assert json.loads(receipts["excess"].content)["code"] == "agent_tool_budget"
                assert "请用已读依据回答" in messages[0].content
                reply = AIMessage(content="已按已读证据完成")
            return ChatResult(generations=[ChatGeneration(message=reply)])

    class OneSearch(Corpus):
        async def search_knowledge(self, query, **kwargs):
            assert query == "first"
            self.arrived += 1
            return {"evidence": ["fixture evidence"]}

    async def run():
        corpus = OneSearch()
        service = KnowledgeAgentService(Batch(), corpus, tool_calls=1)
        result = await service.investigate("test")
        assert result["answer"] == "已按已读证据完成"
        assert corpus.arrived == 1

    asyncio.run(run())


def test_document_lookup_answer_includes_document_sources():
    source = {"document_id": "doc-test", "source_path": "L2/A.md", "source_sha256": "digest"}

    class LookupChat(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            if isinstance(messages[-1], HumanMessage):
                reply = AIMessage(content="", tool_calls=[
                    dict(name="find_documents", args={"term": "A"}, id="lookup", type="tool_call")
                ])
            else:
                assert source["source_path"] in messages[-1].content
                reply = AIMessage(content="历史需求 A")
            return ChatResult(generations=[ChatGeneration(message=reply)])

    class LookupCorpus(Corpus):
        async def find_documents(self, **kwargs):
            return {"items": [source]}

    async def run():
        service = KnowledgeAgentService(LookupChat(), LookupCorpus())
        result = await service.investigate("涉及哪些历史需求？")
        assert result["sources"] == [dict(call_id="lookup", **source)]

    asyncio.run(run())


def test_tool_protocol_text_is_a_failed_answer_in_trace_and_evaluation(tmp_path):
    from naiyue_rag.core.trace_settings import TraceSettings
    from naiyue_rag.storage.trace_store import TraceReader
    from naiyue_rag.trace.writer import TraceWriter
    from naiyue_rag.validation.evaluation_pair import attempt

    raw = '<tool_call>{"name":"search_knowledge","arguments":{"query":"TC-05"}}</tool_call>'

    class TextOnlyChat(Chat):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            question = messages[-1].text
            reply = raw if "bad output" in question else "协议示例为 " + raw
            return ChatResult(generations=[ChatGeneration(message=AIMessage(content=reply))])

    path = tmp_path / "trace.sqlite3"

    async def run():
        corpus = Corpus()
        async with TraceWriter(path, TraceSettings()) as writer:
            service = KnowledgeAgentService(TextOnlyChat(), corpus, trace_writer=writer)
            try:
                handle = service.submit("bad output")
                failed = await attempt(handle.result, 10)
                assert failed["run_status"] == "error"
                assert failed["stop_reason"] == "agent_invalid_tool_response"
                assert (await service.investigate("explain protocol"))["answer"] == "协议示例为 " + raw
                assert corpus.arrived == 0
                return handle.task_id
            finally:
                await service.aclose()

    task = TraceReader(path).read_task(asyncio.run(run()))
    assert task["summary"]["stop_reason"] == "agent_invalid_tool_response"
    assert task["summary"]["tool_calls"] == 0
