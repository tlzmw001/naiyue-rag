"""A reusable async graph with per-invocation knowledge scope and budgets."""

import asyncio
import hashlib
from contextvars import ContextVar
from dataclasses import dataclass, field
from importlib.resources import files
import json
import math
import logging
import time
import uuid
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware, wrap_model_call, wrap_tool_call
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langchain.tools import ToolRuntime
from langsmith import tracing_context

from .access import KnowledgeAccess, tool_sources, validate_submission_input
from .sources import InvalidToolResponse as InvalidToolResponse
from .sources import finalize_answer, remember_titles
from .sources import validate_answer_protocol as validate_answer_protocol
from .trace_observation import model_request, observed_tool, _failure_state
from ..trace.writer import payload

LOGGER = logging.getLogger(__name__)
mcp_deadline = ContextVar("mcp_deadline", default=None)

@dataclass
class TaskContext:
    revision: int
    scope: tuple | None
    excluded: tuple
    deadline: float
    tool_limit: int
    permits: asyncio.Semaphore
    recorder: Any = None
    model_attempts: int = 0
    tool_attempts: int = 0
    model_events: dict = field(default_factory=dict)
    tool_events: dict = field(default_factory=dict)
    calls: list = field(default_factory=list)
    rounds: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    titles: dict = field(default_factory=dict)

    def options(self):
        remaining = self.deadline - asyncio.get_running_loop().time()
        if remaining <= 0:
            raise TimeoutError("agent_timeout")
        return dict(
            expected_revision=self.revision,
            timeout_seconds=remaining,
            scope_document_ids=None if self.scope is None else list(self.scope),
            exclude_document_ids=list(self.excluded),
        )


@dataclass(frozen=True)
class KnowledgeTask:
    task_id: str
    _task: asyncio.Task
    deadline: float | None = None

    async def result(self):
        return await self._task


class KnowledgeAgentService:
    def __init__(
        self,
        model,
        access: KnowledgeAccess,
        *,
        capacity=30,
        model_calls=8,
        tool_calls=12,
        parallel_tools=2,
        timeout_seconds=180,
        max_input_bytes=65536,
        model_concurrency=30,
        max_answer_bytes=65536,
        trace_writer=None,
        trace_configuration=None,
        model_input_observer=None,
    ):
        for value in (
            capacity,
            model_calls,
            tool_calls,
            parallel_tools,
            max_input_bytes,
            model_concurrency,
            max_answer_bytes,
        ):
            if type(value) is not int or value <= 0:
                raise ValueError("agent_invalid_settings")
        if (
            type(timeout_seconds) not in (int, float)
            or not math.isfinite(timeout_seconds)
            or timeout_seconds <= 0
        ):
            raise ValueError("agent_invalid_settings")
        self._budgets = dict(capacity=capacity, model_calls=model_calls, tool_calls=tool_calls,
                             parallel_tools=parallel_tools, timeout_seconds=timeout_seconds,
                             max_input_bytes=max_input_bytes, model_concurrency=model_concurrency,
                             max_answer_bytes=max_answer_bytes)
        self._trace_writer = trace_writer
        self._trace_configuration = trace_configuration
        self._capacity = capacity
        self._tasks = {}
        self._closed = False
        self._model_calls = model_calls
        self._tool_calls = tool_calls
        self._parallel = parallel_tools
        self._timeout = timeout_seconds
        self._max_input = max_input_bytes
        self._access = access
        self._max_answer_bytes = max_answer_bytes
        model_slots = asyncio.Semaphore(model_concurrency)

        @wrap_model_call
        async def model_stage(request, handler):
            ctx = request.runtime.context
            if len(ctx.rounds) + 1 == model_calls or len(ctx.calls) >= tool_calls:
                instruction = "工具预算已结束。请用已读依据回答，并说明剩余的证据缺口。"
                request = request.override(
                    tools=[],
                    system_message=SystemMessage(content=request.system_message.text + "\n" + instruction),
                )
            started = time.monotonic()
            async with model_slots:
                admitted = time.monotonic()
                ctx.model_attempts += 1
                event = (model_request(ctx, request, admitted - started)
                         if ctx.recorder and ctx.recorder.accepted else None)
                try:
                    if model_input_observer is not None:
                        model_input_observer(ctx.model_attempts, request.messages)
                    response = await handler(request)
                except BaseException as exc:
                    if event:
                        ctx.recorder.observe("model_response", parent=event, state=_failure_state(exc),
                                             data={"error_type": type(exc).__name__,
                                                   "elapsed_seconds": time.monotonic() - admitted})
                    raise
            usage = next((m.usage_metadata for m in response.result if isinstance(m, AIMessage)), None)
            if event:
                reply = ctx.recorder.observe("model_response", parent=event, data={
                    "usage": None if usage is None else {
                        key: usage.get(key) for key in ("input_tokens", "output_tokens", "total_tokens")
                    },
                    "elapsed_seconds": time.monotonic() - admitted,
                    "stop_reasons": [reason for m in response.result
                                     if isinstance(reason := m.response_metadata.get("finish_reason"), str)
                                     and len(reason) <= 80],
                })
                for message in response.result:
                    for call in getattr(message, "tool_calls", ()):
                        ctx.model_events[(message.id, call["id"])] = reply
            ctx.rounds.append(
                dict(wait_seconds=admitted - started, seconds=time.monotonic() - admitted, usage=usage)
            )
            return response

        async def validate_tool(request, handler, fields):
            call = request.tool_call
            if fields is not None:
                if call["args"].keys() - fields.keys():
                    return ToolMessage(
                        tool_call_id=call["id"],
                        name=call["name"],
                        status="error",
                        content=json.dumps(
                            dict(code="unknown_argument", allowed_parameters=sorted(fields)),
                            ensure_ascii=False,
                        ),
                    )
            return await handler(request)

        @wrap_tool_call
        async def check_arguments(request, handler):
            return await observed_tool(request, handler, validate_tool)

        async def invoke(runtime, name, **kwargs):
            ctx = runtime.context
            if len(ctx.calls) >= ctx.tool_limit:
                return ToolMessage(
                    tool_call_id=runtime.tool_call_id, name=name, status="error",
                    content=json.dumps(dict(code="agent_tool_budget", message="工具预算已用完，请用已读证据回答。"),
                                       ensure_ascii=False),
                )
            record = dict(tool=name, call_id=runtime.tool_call_id, status="started")
            ctx.calls.append(record)
            started = time.monotonic()
            async with ctx.permits:
                admitted = time.monotonic()
                options = ctx.options()
                try:
                    if name == "search_knowledge":
                        subset = kwargs.pop("documents", None)
                        if subset is not None:
                            if ctx.scope is not None and not set(subset) <= set(ctx.scope):
                                raise ValueError("agent_invalid_scope")
                            options["scope_document_ids"] = subset
                    result = await getattr(access, name)(**kwargs, **options)
                except ValueError as exc:
                    code = getattr(exc, "code", None)
                    if code is None and exc.args == ("agent_invalid_scope",):
                        code = "agent_invalid_scope"
                    hints = {
                        "document_limit_exceeded": "返回内容超出预算。缩小范围或改查其他证据；单行超限时标明该行未读全。",
                        "encoding_input_limit": "搜索词超出编码预算。保留需求名称和关键行为，缩短 query 后重试。",
                        "query_invalid_request": "核对工具参数、文档 ID、行范围或分页游标后再调用。",
                        "query_invalid_scope": "请用本次任务可见的文档 ID，可先用 find_documents 定位。",
                        "agent_invalid_scope": "请缩小 documents 到任务可见范围。",
                    }
                    if code not in hints:
                        raise
                    record.update(
                        status="error",
                        code=code,
                        wait_seconds=admitted - started,
                        seconds=time.monotonic() - admitted,
                    )
                    return ToolMessage(
                        tool_call_id=runtime.tool_call_id,
                        name=name,
                        status="error",
                        content=json.dumps(dict(code=code, message=hints[code]), ensure_ascii=False),
                    )
                record.update(
                    status="completed", wait_seconds=admitted - started, seconds=time.monotonic() - admitted
                )
                ctx.sources.extend(tool_sources(name, result, runtime.tool_call_id))
                remember_titles(ctx.titles, name, result)
                if name == "search_knowledge":
                    record["retrieval_trace_id"] = (
                        result.get("observations", {}).get("retrieval", {}).get("trace_id")
                    )
                    if "candidate_trace" in result:
                        record["candidate_trace"] = result["candidate_trace"]
                    result = {k: result[k] for k in ("status", "evidence", "omitted") if k in result}
                return json.dumps(result, ensure_ascii=False)

        async def search_knowledge(
            query: str, runtime: ToolRuntime[Any], documents: list[str] | None = None
        ):
            """检索知识块和原文定位，可限定本轮文档。"""
            return await invoke(runtime, "search_knowledge", query=query, documents=documents)

        async def find_documents(runtime: ToolRuntime[Any], term: str = "", cursor: str | None = None):
            """按名称或 ID 定位文档，空词列目录。"""
            return await invoke(runtime, "find_documents", term=term, cursor=cursor)

        async def read_document(
            document_id: str,
            runtime: ToolRuntime[Any],
            start_line: int | None = None,
            end_line: int | None = None,
            cursor: str | None = None,
            mode: str | None = None,
            offset: int | None = None,
            limit: int | None = None,
        ):
            """默认读正文。offset 从 1 开始，limit 为行数，next_line 可继续。mode=outline 查目录。"""
            return await invoke(
                runtime,
                "read_document",
                document_id=document_id,
                start_line=start_line,
                end_line=end_line,
                cursor=cursor,
                mode=("outline" if cursor is not None else "body") if mode is None else mode,
                offset=offset,
                limit=limit,
            )

        async def related_documents(
            document_id: str,
            runtime: ToolRuntime[Any],
            direction: str = "both",
            relation_type: str | None = None,
            cursor: str | None = None,
        ):
            """查已记录的 markdown_link 引用或 filename_pair 文件名配对。direction 取 in、out、both；空结果仍可搜索正文。"""
            return await invoke(
                runtime,
                "related_documents",
                document_id=document_id,
                direction=direction,
                relation_type=relation_type,
                cursor=cursor,
            )

        resources = files(__package__)
        prompt = resources.joinpath("knowledge.md").read_text(encoding="utf-8")
        skill = resources.joinpath("skills/testing-knowledge/SKILL.md").read_text(encoding="utf-8")
        self._prompt_hash = hashlib.sha256(prompt.encode()).hexdigest()
        self._skill_hash = hashlib.sha256(skill.encode()).hexdigest()
        self._graph = create_agent(
            model,
            tools=[search_knowledge, find_documents, read_document, related_documents],
            context_schema=TaskContext,
            system_prompt=prompt + "\n" + skill,
            middleware=[
                model_stage,
                check_arguments,
                ModelCallLimitMiddleware(run_limit=model_calls, exit_behavior="error"),
            ],
        )

    async def investigate(self, question, **options):
        return await self.submit(question, **options).result()

    def cancel(self, task_id):
        task = self._tasks.get(task_id)
        return task is not None and task.cancel()

    async def aclose(self):
        self._closed = True
        running = list(self._tasks.values())
        for task in running:
            task.cancel()
        await asyncio.gather(*running, return_exceptions=True)
    def monitor_snapshot(self):
        return self._access.service.status() | {
            "warmup": self._access.service.warmup_status(),
            "agent_inflight": len(self._tasks),
            "waiting_for_permit": self._access.waiting_for_permit,
        }
    def _mcp_timeout(self, question, attachment, timeout_seconds):
        return min(self._timeout, validate_submission_input(
            question, attachment, timeout_seconds, max_input=self._max_input, default_timeout=self._timeout
        ))

    async def admit_mcp(self, question, attachment, timeout_seconds):
        if self._closed:
            raise RuntimeError("agent_closed")
        self._mcp_timeout(question, attachment, timeout_seconds)
        service = getattr(self._access, "service", None)
        return await service.require_ready() if service is not None else False
    def submit(
        self,
        question,
        *,
        attachment="",
        expected_revision=None,
        scope_document_ids=None,
        exclude_document_ids=None,
        timeout_seconds=None,
        upstream_run_id=None,
        upstream_call_id=None,
        trusted_seed=(),
    ):
        if self._closed:
            raise RuntimeError("agent_closed")
        seconds = validate_submission_input(question, attachment, timeout_seconds,
                                            max_input=self._max_input, default_timeout=self._timeout)
        if any(
            value is not None and type(value) is not list
            for value in (scope_document_ids, exclude_document_ids)
        ):
            raise ValueError("agent_invalid_scope")
        scope_document_ids = None if scope_document_ids is None else list(scope_document_ids)
        exclude_document_ids = list(exclude_document_ids or [])
        if len(self._tasks) >= self._capacity:
            raise RuntimeError("agent_overloaded")
        for upstream in (upstream_run_id, upstream_call_id):
            if upstream is not None and (type(upstream) is not str or len(upstream) > 256):
                raise ValueError("agent_invalid_correlation")
        deadline = asyncio.get_running_loop().time() + min(seconds, self._timeout)
        if (admission_deadline := mcp_deadline.get()) is not None:
            deadline = min(deadline, admission_deadline)
        uid = uuid.uuid4().hex
        recorder = self._trace_writer.start(
            uid, question, attachment, upstream_run_id=upstream_run_id, upstream_call_id=upstream_call_id,
            scope=scope_document_ids, excluded=exclude_document_ids,
            expected_revision=expected_revision, timeout_seconds=min(seconds, self._timeout),
            capture_profile="retrieval_and_calls", budgets=self._budgets,
        ) if self._trace_writer else None
        task = asyncio.create_task(
            self._run(
                uid,
                deadline,
                question,
                attachment,
                expected_revision,
                scope_document_ids,
                exclude_document_ids,
                recorder,
                trusted_seed,
            )
        )
        self._tasks[uid] = task

        def finished(done):
            self._tasks.pop(uid, None)
            if done.cancelled() and recorder:
                recorder.seal("cancelled", stop_reason="cancelled", model_calls=0, tool_calls=0)
            if not done.cancelled():
                done.exception()

        task.add_done_callback(finished)
        return KnowledgeTask(uid, task, deadline)
    async def _run(
        self,
        uid,
        deadline,
        question,
        attachment,
        expected_revision,
        scope_document_ids,
        exclude_document_ids,
        recorder,
        trusted_seed,
    ):
        started = asyncio.get_running_loop().time()
        ctx = None

        def trace_summary(stop_reason):
            return dict(
                stop_reason=stop_reason,
                elapsed_seconds=asyncio.get_running_loop().time() - started,
                model_calls=ctx.model_attempts if ctx else 0,
                tool_calls=ctx.tool_attempts if ctx else 0,
                tool_budget_used=len(ctx.calls) if ctx else 0,
            )

        try:
            async with asyncio.timeout_at(deadline):
                with tracing_context(enabled=False):
                    snapshot = await self._access.snapshot(
                        expected_revision=expected_revision,
                        scope_document_ids=scope_document_ids,
                        exclude_document_ids=exclude_document_ids,
                        timeout_seconds=max(0, deadline - asyncio.get_running_loop().time()),
                    )
                    if recorder and recorder.accepted:
                        try:
                            refs = (payload("configuration", self._trace_configuration),
                                    payload("snapshot", snapshot))
                        except (TypeError, ValueError, RecursionError) as exc:
                            recorder.missing.append(("snapshot", type(exc).__name__))
                            LOGGER.warning("trace_snapshot_projection_failed task_id=%s error_type=%s",
                                           uid, type(exc).__name__)
                            refs = ()
                        recorder.observe("snapshot", data={
                            "revision": snapshot["revision"],
                            "bundle_id": snapshot.get("bundle_id", snapshot.get("bundle")),
                        }, payloads=refs)
                    ctx = TaskContext(
                        snapshot["revision"],
                        None if scope_document_ids is None else tuple(scope_document_ids),
                        tuple(exclude_document_ids or ()),
                        deadline,
                        self._tool_calls,
                        asyncio.Semaphore(self._parallel),
                        recorder,
                    )
                    remember_titles(ctx.titles, "search_knowledge", {"evidence": trusted_seed})
                    message = json.dumps(dict(question=question, attachment=attachment), ensure_ascii=False)
                    state = await self._graph.ainvoke(
                        {"messages": [("user", message)]},
                        context=ctx,
                        config={"recursion_limit": self._model_calls * 4 + 8},
                    )
                    result = dict(
                        task_id=uid,
                        prompt_sha256=self._prompt_hash,
                        skill_sha256=self._skill_hash,
                        revision=ctx.revision,
                        **finalize_answer(state["messages"][-1].text, ctx.titles, self._max_answer_bytes),
                        run_status="completed",
                        stop_reason="answered",
                        calls=ctx.calls,
                        rounds=ctx.rounds,
                        sources=ctx.sources,
                        bundle_id=snapshot.get("bundle_id"),
                    )
            if recorder:
                result["archive_status"] = recorder.submit_finish(
                    "completed", {key: value for key, value in result.items() if key not in {"calls", "rounds"}},
                    **trace_summary("answered"),
                )
            return result
        except asyncio.CancelledError:
            if recorder:
                recorder.seal("cancelled", **trace_summary("cancelled"))
            LOGGER.info("knowledge_task_cancelled task_id=%s", uid)
            raise
        except Exception as exc:
            if recorder:
                code = getattr(exc, "code", type(exc).__name__)
                status = "timed_out" if isinstance(exc, TimeoutError) or code == "retrieval_timeout" else "failed"
                recorder.seal(status, **trace_summary(code))
            LOGGER.warning("knowledge_task_failed task_id=%s error_type=%s", uid, type(exc).__name__)
            raise
