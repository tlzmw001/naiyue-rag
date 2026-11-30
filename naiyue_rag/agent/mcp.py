"""Run the authenticated Knowledge Agent MCP service on its configured IP."""

import argparse
import asyncio
from contextlib import asynccontextmanager
import hmac
from ipaddress import IPv6Address
import json
import logging
import os
import re
from uuid import uuid4
import time

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import CallToolResult, TextContent
from pydantic import UUID4
from starlette.responses import JSONResponse

from ..core.application_settings import DEFAULT_MCP_HOST, MCPSettings, load_application_settings
from ..core.errors import StorageError
from ..storage.git_sync_store import SyncError
from ..serving.control import RetrievalError
from ..serving.warmup import online_request, pin_empty
from .host import open_knowledge_agent
from .runtime import mcp_deadline

LOGGER = logging.getLogger(__name__)
TOKEN_ENV = "NAIYUE_RAG_MCP_TOKEN"
SYNC_TOKEN_ENV = "NAIYUE_RAG_MCP_SYNC_TOKEN"
RESULT_BUDGET = 60 * 1024
_LOOPBACK_HOSTS = ("127.0.0.1", "127.0.0.1:*", "localhost", "localhost:*")
_PUBLIC_ERRORS = {
    "agent_closed", "agent_overloaded", "agent_invalid_request", "agent_input_limit",
    "agent_invalid_deadline", "agent_answer_limit", "agent_empty_answer", "agent_invalid_tool_response",
    "catalog_revision_conflict", "retrieval_overloaded", "retrieval_timeout",
}


def _allowed_hosts(host, port):
    address = MCPSettings(host).host
    if port is not None and (type(port) is not int or not 1 <= port <= 65535):
        raise ValueError("mcp_invalid_port")
    if address == DEFAULT_MCP_HOST:
        return _LOOPBACK_HOSTS
    if port is None:
        raise ValueError("mcp_invalid_port")
    authority = f"[{address}]" if ":" in address else address
    with_port = f"{authority}:{port}"
    return (authority, with_port) if port == 80 else (with_port,)


def _canonical_authority(authority):
    if not authority.startswith(b"["):
        return authority
    literal, closing_bracket, port = authority[1:].partition(b"]")
    if not closing_bracket or b"%" in literal:
        return b""
    try:
        address = IPv6Address(literal.decode("ascii"))
    except ValueError:
        return b""
    return b"[" + str(address).encode("ascii") + b"]" + port


class MCPBoundary:
    def __init__(self, app, token, sync_token=None, *, allowed_hosts=_LOOPBACK_HOSTS):
        if not isinstance(token, str) or re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token) is None:
            raise ValueError("mcp_invalid_token")
        self.app = app
        self.allowed_hosts = frozenset(host.encode("ascii") for host in allowed_hosts)
        self.expected = ("Bearer " + token).encode("ascii")
        if sync_token is not None and (sync_token == token or not isinstance(sync_token, str)
                                       or re.fullmatch(r"[A-Za-z0-9_-]{32,128}", sync_token) is None):
            raise ValueError("mcp_invalid_sync_token")
        self.sync_auth = ("Bearer " + sync_token).encode("ascii") if sync_token else None

    def _allows_host(self, authority):
        base, separator, port = authority.rpartition(b":")
        if separator and base + b":*" in self.allowed_hosts:
            return 0 < len(port) <= 5 and port.isdigit() and 0 < int(port) <= 65535
        return authority in self.allowed_hosts

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {}
        for key, value in scope["headers"]:
            headers.setdefault(key.lower(), []).append(value)
        auth = headers.get(b"authorization", [])
        manage_sync = len(auth) == 1 and self.sync_auth is not None and hmac.compare_digest(auth[0], self.sync_auth)
        if len(auth) != 1 or not (manage_sync or hmac.compare_digest(auth[0], self.expected)):
            return await JSONResponse({"code": "mcp_unauthorized"}, status_code=401)(scope, receive, send)
        hosts = headers.get(b"host", [])
        host = _canonical_authority(hosts[0]) if len(hosts) == 1 else b""
        if not self._allows_host(host) or b"origin" in headers:
            return await JSONResponse({"code": "mcp_origin_denied"}, status_code=403)(scope, receive, send)
        if host != hosts[0]:
            # The SDK matches Host as text. Forward the verified IPv6 spelling it expects.
            scope = scope | {"headers": [(key, host if key.lower() == b"host" else value)
                                         for key, value in scope["headers"]]}
        await self.app(scope | {"naiyue_manage_git_sync": manage_sync}, receive, send)


def _wire_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _error(code):
    return CallToolResult(content=[TextContent(type="text", text=code)], is_error=True)


def _answer(result, request_id, archive_status, repository_paths=None):
    paths = repository_paths or {}
    sources = [
        ({"title": item["title"], "path": paths[item["source_path"]]}
         if item["source_path"] in paths else {"title": item["title"]})
        for item in result.get("selected_sources", ())
    ]
    output = {
        "task_id": result["task_id"], "request_id": request_id, "answer": result["answer"],
        "revision": result["revision"], "archive_status": result.get("archive_status", archive_status),
        "source_count": len(sources), "sources": [], "sources_truncated": True,
    }
    # Leave room for the client projection and the protocol envelope.
    remaining = RESULT_BUDGET - _wire_size(output)
    if remaining < 0:
        return _error("agent_answer_limit")
    for source in sources:
        remaining -= _wire_size(source) + 1
        if remaining < 0:
            break
        output["sources"].append(source)
    output["sources_truncated"] = len(output["sources"]) != len(sources)
    return CallToolResult(content=[], structured_content=output)


def create_mcp_app(open_host, *, token, max_request_bytes, sync_token=None, host=DEFAULT_MCP_HOST, port=None,
                   monitor_factory=None):
    allowed_hosts = _allowed_hosts(host, port)
    @asynccontextmanager
    async def lifespan(_server):
        async with open_host() as (agent, archive_status, *sync):
            state = (agent, archive_status, {}, sync[0] if sync else None)
            if monitor_factory is None:
                yield (*state, None)
            else:
                with monitor_factory(agent) as monitor:
                    yield (*state, monitor)

    server = MCPServer("naiyue-knowledge-agent", lifespan=lifespan)

    @server.tool()
    async def investigate_knowledge(
        question: str, ctx: Context, attachment: str = "", expected_revision: int | None = None,
        timeout_seconds: float | None = None, request_id: UUID4 | None = None,
    ) -> CallToolResult:
        """查证共享知识库并返回带来源的答案。需要主动取消时，调用前自行生成 request_id。"""
        received = asyncio.get_running_loop().time()
        agent, archive_status, active, sync, monitor = ctx.request_context.lifespan_context
        key = str(request_id or uuid4())
        attempt = monitor.start(key) if monitor else None
        outcome, code = "failed", "agent_request_failed"
        output = {}
        try:
            if key in active:
                outcome, code = "rejected", "agent_request_in_use"
                return _error(code)
            try:
                admit = getattr(agent, "admit_mcp", None)
                budget = getattr(agent, "_mcp_timeout", None)
                seconds = budget(question, attachment, timeout_seconds) if budget else None
                deadline = received + seconds if seconds is not None else None
                async with asyncio.timeout_at(deadline):
                    empty = await admit(question, attachment, timeout_seconds) if admit else False
                if deadline is not None:
                    timeout_seconds = deadline - asyncio.get_running_loop().time()
                    if timeout_seconds <= 0:
                        raise TimeoutError
                if key in active:
                    outcome, code = "rejected", "agent_request_in_use"
                    return _error(code)
                pin = pin_empty.set(empty)
                online = online_request.set(True)
                task_budget = mcp_deadline.set(deadline)
                try:
                    task = agent.submit(question, attachment=attachment, expected_revision=expected_revision,
                                        timeout_seconds=timeout_seconds, upstream_call_id=key)
                finally:
                    mcp_deadline.reset(task_budget)
                    online_request.reset(online)
                    pin_empty.reset(pin)
            except TimeoutError:
                outcome, code = "timeout", "agent_timeout"
                return _error(code)
            except RetrievalError as exc:
                code = exc.code
                outcome = "timeout" if code == "retrieval_timeout" else "rejected"
                if exc.detail is None:
                    return _error(code)
                return CallToolResult(content=[TextContent(type="text", text=exc.detail["message"])],
                                      structured_content={"error": exc.detail}, is_error=True)
            except StorageError as exc:
                outcome, code = "rejected", exc.code
                return _error(code)
            except (ValueError, RuntimeError) as exc:
                outcome = "rejected"
                code = str(exc) if str(exc) in _PUBLIC_ERRORS else "agent_invalid_request"
                return _error(code)
            output["task_id"] = task.task_id
            active[key] = task.task_id
            if attempt:
                monitor.accept(attempt[0], key, attempt[1], task.task_id)
            try:
                result = await task.result()
                selected = result.get("selected_sources", ())
                output.update(archive_status=result.get("archive_status", archive_status),
                              source_count=len(selected))
                paths = {}
                task_deadline = getattr(task, "deadline", None)
                if task_deadline is not None:
                    deadline = task_deadline if deadline is None else min(deadline, task_deadline)
                if sync is not None and selected and (deadline is None or asyncio.get_running_loop().time() < deadline):
                    try:
                        async with asyncio.timeout_at(deadline):
                            paths = await asyncio.to_thread(
                                sync.repository_paths, result["revision"], result.get("bundle_id"),
                                [item["source_path"] for item in selected],
                            )
                    except (OSError, ValueError) as exc:
                        LOGGER.warning("mcp_repository_paths_failed task_id=%s error_type=%s",
                                       task.task_id, type(exc).__name__)
                reply = _answer(result, key, archive_status, paths)
                if reply.is_error:
                    code = "agent_answer_limit"
                else:
                    outcome, code = "success", None
                    output.update(reply.structured_content)
                return reply
            except asyncio.CancelledError:
                outcome, code = "cancelled", "agent_cancelled"
                if asyncio.current_task().cancelling():
                    agent.cancel(task.task_id)
                    raise
                return _error(code)
            except TimeoutError:
                outcome, code = "timeout", "agent_timeout"
                return _error(code)
            except RetrievalError as exc:
                code = exc.code
                outcome = "timeout" if code == "retrieval_timeout" else "rejected"
                if exc.detail is not None:
                    return CallToolResult(content=[TextContent(type="text", text=exc.detail["message"])],
                                          structured_content={"error": exc.detail}, is_error=True)
                return _error(code)
            except Exception as exc:
                candidate = getattr(exc, "code", None) or str(exc)
                LOGGER.warning("mcp_investigation_failed task_id=%s error_type=%s",
                               task.task_id, type(exc).__name__)
                code = candidate if isinstance(candidate, str) and candidate in _PUBLIC_ERRORS else code
                if code == "retrieval_timeout":
                    outcome = "timeout"
                return _error(code)
            finally:
                active.pop(key, None)
        finally:
            if attempt:
                identity, created, tick = attempt
                monitor.finish(identity, key, created, round((time.monotonic() - tick) * 1000),
                               outcome, code, output)

    @server.tool()
    async def cancel_knowledge_task(request_id: UUID4, ctx: Context) -> CallToolResult:
        """取消本服务中该请求 ID 对应的在途查证。"""
        agent, _, active, _, _ = ctx.request_context.lifespan_context
        task_id = active.get(str(request_id))
        return CallToolResult(content=[], structured_content={
            "cancelled": task_id is not None and agent.cancel(task_id),
        })

    if sync_token is not None:
        @server.tool()
        async def sync_knowledge(ctx: Context, job_id: UUID4 | None = None) -> CallToolResult:
            """触发配置的 Git 知识库同步，或查询已有任务的状态。"""
            request = ctx.request_context.request
            if not getattr(request, "scope", {}).get("naiyue_manage_git_sync"):
                return _error("sync_forbidden")
            _, _, _, sync, _ = ctx.request_context.lifespan_context
            if sync is None:
                return _error("sync_unconfigured")
            try:
                if job_id is None:
                    result = await asyncio.to_thread(sync.request_sync)
                else:
                    result = await asyncio.to_thread(sync.status, str(job_id))
            except SyncError as exc:
                return _error(exc.code)
            return CallToolResult(content=[], structured_content=result)

    transport = TransportSecuritySettings(allowed_hosts=list(allowed_hosts))
    app = server.streamable_http_app(stateless_http=True, max_request_body_size=max_request_bytes,
                                    transport_security=transport)
    return MCPBoundary(app, token, sync_token, allowed_hosts=allowed_hosts)


def main():
    import uvicorn
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--port", required=True, type=int)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port requires a value between 1 and 65535")
    token = os.environ.get(TOKEN_ENV)
    if not token or re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token) is None:
        parser.error(f"set {TOKEN_ENV} to a 32–128 character URL-safe secret")
    settings = load_application_settings(args.config)
    sync_token = os.environ.get(SYNC_TOKEN_ENV) if settings.git_sync is not None else None
    monitor_factory = None
    if settings.monitoring.enabled:
        from ..monitor.runtime import Monitor

        def monitor_factory(agent):
            return Monitor(settings, args.model, agent.monitor_snapshot)

    # The MCP SDK configures root logging during app construction.
    httpx_logger = logging.getLogger("httpx")
    if httpx_logger.level == logging.NOTSET:
        httpx_logger.setLevel(logging.WARNING)

    app = create_mcp_app(lambda: open_knowledge_agent(settings, args.model, serve_git_sync=True), token=token,
                         max_request_bytes=settings.service.max_request_bytes, sync_token=sync_token,
                         host=settings.mcp.host, port=args.port, monitor_factory=monitor_factory)
    uvicorn.run(app, host=settings.mcp.host, port=args.port, proxy_headers=False, workers=1,
                timeout_graceful_shutdown=settings.service.shutdown_timeout_seconds, access_log=False)


if __name__ == "__main__":
    main()
