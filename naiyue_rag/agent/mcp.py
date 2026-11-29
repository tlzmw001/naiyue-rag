"""Run the authenticated Knowledge Agent MCP service on loopback."""

import argparse
import asyncio
from contextlib import asynccontextmanager
import hmac
import json
import logging
import os
import re
from urllib.parse import urlsplit
from uuid import uuid4

from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp_types import CallToolResult, TextContent
from pydantic import UUID4
from starlette.responses import JSONResponse

from ..core.application_settings import load_application_settings
from ..storage.git_sync_store import SyncError
from .host import open_knowledge_agent

LOGGER = logging.getLogger(__name__)
TOKEN_ENV = "NAIYUE_RAG_MCP_TOKEN"
SYNC_TOKEN_ENV = "NAIYUE_RAG_MCP_SYNC_TOKEN"
RESULT_BUDGET = 60 * 1024
_PUBLIC_ERRORS = {
    "agent_closed", "agent_overloaded", "agent_invalid_request", "agent_input_limit",
    "agent_invalid_deadline", "agent_answer_limit", "agent_empty_answer", "agent_invalid_tool_response",
    "catalog_revision_conflict", "retrieval_overloaded", "retrieval_timeout",
}


class MCPBoundary:
    def __init__(self, app, token, sync_token=None):
        if not isinstance(token, str) or re.fullmatch(r"[A-Za-z0-9_-]{32,128}", token) is None:
            raise ValueError("mcp_invalid_token")
        self.app = app
        self.expected = ("Bearer " + token).encode("ascii")
        if sync_token is not None and (sync_token == token or not isinstance(sync_token, str)
                                       or re.fullmatch(r"[A-Za-z0-9_-]{32,128}", sync_token) is None):
            raise ValueError("mcp_invalid_sync_token")
        self.sync_auth = ("Bearer " + sync_token).encode("ascii") if sync_token else None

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
        try:
            host = urlsplit("http://" + hosts[0].decode("ascii")) if len(hosts) == 1 else None
            local = (host and host.hostname in ("127.0.0.1", "localhost")
                     and host.username is None and host.password is None
                     and not (host.path or host.query or host.fragment))
        except (ValueError, UnicodeError):
            local = False
        if not local or b"origin" in headers:
            return await JSONResponse({"code": "mcp_origin_denied"}, status_code=403)(scope, receive, send)
        await self.app(scope | {"naiyue_manage_git_sync": manage_sync}, receive, send)


def _wire_size(value):
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def _error(code):
    return CallToolResult(content=[TextContent(type="text", text=code)], is_error=True)


def _answer(result, request_id, archive_status):
    sources = result["sources"]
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


def create_mcp_app(open_host, *, token, max_request_bytes, sync_token=None):
    @asynccontextmanager
    async def lifespan(_server):
        async with open_host() as (agent, archive_status, *sync):
            yield (agent, archive_status, {}, sync[0] if sync else None)

    server = MCPServer("naiyue-knowledge-agent", lifespan=lifespan)

    @server.tool()
    async def investigate_knowledge(
        question: str, ctx: Context, attachment: str = "", expected_revision: int | None = None,
        timeout_seconds: float | None = None, request_id: UUID4 | None = None,
    ) -> CallToolResult:
        """查证共享知识库并返回带来源的答案。需要主动取消时，调用前自行生成 request_id。"""
        agent, archive_status, active, _ = ctx.request_context.lifespan_context
        key = str(request_id or uuid4())
        if key in active:
            return _error("agent_request_in_use")
        try:
            task = agent.submit(question, attachment=attachment, expected_revision=expected_revision,
                                timeout_seconds=timeout_seconds, upstream_call_id=key)
        except (ValueError, RuntimeError) as exc:
            return _error(str(exc) if str(exc) in _PUBLIC_ERRORS else "agent_invalid_request")
        active[key] = task.task_id
        try:
            return _answer(await task.result(), key, archive_status)
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                agent.cancel(task.task_id)
                raise
            return _error("agent_cancelled")
        except TimeoutError:
            return _error("agent_timeout")
        except Exception as exc:
            code = getattr(exc, "code", None) or str(exc)
            LOGGER.warning("mcp_investigation_failed task_id=%s error_type=%s",
                           task.task_id, type(exc).__name__)
            return _error(code if isinstance(code, str) and code in _PUBLIC_ERRORS else "agent_request_failed")
        finally:
            active.pop(key, None)

    @server.tool()
    async def cancel_knowledge_task(request_id: UUID4, ctx: Context) -> CallToolResult:
        """取消本服务中该请求 ID 对应的在途查证。"""
        agent, _, active, _ = ctx.request_context.lifespan_context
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
            _, _, _, sync = ctx.request_context.lifespan_context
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

    transport = TransportSecuritySettings(allowed_hosts=["localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*"])
    app = server.streamable_http_app(stateless_http=True, max_request_body_size=max_request_bytes,
                                    transport_security=transport)
    return MCPBoundary(app, token, sync_token)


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
    app = create_mcp_app(lambda: open_knowledge_agent(settings, args.model, serve_git_sync=True), token=token,
                         max_request_bytes=settings.service.max_request_bytes, sync_token=sync_token)
    uvicorn.run(app, host=settings.service.host, port=args.port, proxy_headers=False, workers=1,
                timeout_graceful_shutdown=settings.service.shutdown_timeout_seconds, access_log=False)


if __name__ == "__main__":
    main()
