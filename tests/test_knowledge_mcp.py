import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from importlib.resources import files
import json
import socket
import sys
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import httpx2
from mcp.client.client import Client
from mcp.client.streamable_http import streamable_http_client
import pytest
from starlette.testclient import TestClient
import uvicorn
import yaml

from naiyue_rag.agent.mcp import RESULT_BUDGET, _answer, _wire_size, create_mcp_app
from naiyue_rag.agent.runtime import InvalidToolResponse


TOKEN = "syntheticMcpToken_" + "a" * 24


class Agent:
    def __init__(self):
        self.inputs = {}

    def submit(self, question, **options):
        self.inputs = options

        async def answer():
            if question == "timed-out":
                raise TimeoutError
            if question == "invalid-tool-response":
                raise InvalidToolResponse(InvalidToolResponse.code)
            return {"task_id": "fixture-task", "revision": 1, "answer": question,
                    "sources": [], "archive_status": "pending"}
        return SimpleNamespace(task_id="fixture-task", result=answer)

    def cancel(self, task_id):
        raise AssertionError("a completed request should already be removed")


def test_mcp_rejects_unauthenticated_requests_and_associates_trace():
    agent = Agent()

    @asynccontextmanager
    async def open_host():
        yield agent, "disabled"

    app = create_mcp_app(open_host, token=TOKEN, max_request_bytes=65536)
    headers = {"Authorization": "Bearer " + TOKEN, "Accept": "application/json,text/event-stream",
               "Content-Type": "application/json"}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        assert client.post("/mcp", json=message).status_code == 401
        assert client.post("/mcp", json=message, headers=headers | {"Host": "external.test"}).status_code == 403
        for authority in ("localhost", "localhost:8765", "127.0.0.1:8765"):
            assert client.post("/mcp", json=message, headers=headers | {"Host": authority}).status_code == 200
        for authority in ("localhost:abc", "localhost:0", "127.0.0.1:65536", "192.0.2.18:8765"):
            assert client.post("/mcp", json=message, headers=headers | {"Host": authority}).status_code == 403
        assert client.post("/mcp", json=message, headers=headers | {"Origin": "http://other"}).status_code == 403
        assert client.post("/mcp", content=b" " * 65537, headers=headers).status_code == 413
        ok = client.post("/mcp", json=message, headers=headers)
        assert "investigate_knowledge" in ok.text
        message.update(method="tools/call", params={"name": "investigate_knowledge", "arguments": {
            "question": "TC-05", "attachment": "当前需求", "expected_revision": 1,
            "timeout_seconds": 2.5, "request_id": "ee8fd4c2-15b2-461f-9417-28510daf1143",
        }})
        ok = client.post("/mcp", json=message, headers=headers)
        assert "fixture-task" in ok.text
        assert agent.inputs == {"attachment": "当前需求", "expected_revision": 1, "timeout_seconds": 2.5,
                                "upstream_call_id": message["params"]["arguments"]["request_id"]}
        message["params"]["arguments"]["question"] = "timed-out"
        assert "agent_timeout" in client.post("/mcp", json=message, headers=headers).text
        message["params"]["arguments"]["question"] = "invalid-tool-response"
        reply = client.post("/mcp", json=message, headers=headers)
        frame = next(line.removeprefix("data: ") for line in reply.text.splitlines()
                     if line.startswith("data: "))
        response = json.loads(frame)["result"]
        assert response["isError"] and response["content"][0]["text"] == "agent_invalid_tool_response"


def test_mcp_result_keeps_source_order_and_bounds_serialized_size():
    sources = [{"source_path": f"{index}.md", "title": f"{index}" + "证据" * 3000} for index in range(10)]
    result = _answer({"task_id": "task", "revision": 1, "answer": "结论", "selected_sources": sources}, "request", "pending")
    output = result.structured_content
    assert output["sources"] == [{"title": item["title"]} for item in sources[:3]]
    assert output["source_count"] == 10 and output["sources_truncated"]
    assert _wire_size(output) <= RESULT_BUDGET


class ConcurrentAgent:
    def __init__(self):
        self.tasks = {}
        self.entered = asyncio.Event()
        self.exited = asyncio.Event()
        self.admitted = asyncio.Event()
        self.release = asyncio.Event()
        self.regular_count = 0
        self.lifecycles = []

    @asynccontextmanager
    async def open(self):
        self.lifecycles.append("open")
        yield self, "pending"
        self.lifecycles.append("closed")

    def submit(self, question, *, upstream_call_id, **options):
        async def answer():
            if question == "blocked":
                self.entered.set()
                try:
                    await asyncio.Future()
                finally:
                    self.exited.set()
            elif question.isdecimal():
                self.regular_count += 1
                if self.regular_count == 29:
                    self.admitted.set()
                await self.release.wait()
            return {"task_id": upstream_call_id, "revision": 1, "answer": question, "sources": []}

        task = asyncio.create_task(answer())
        self.tasks[upstream_call_id] = task
        task.add_done_callback(lambda _: self.tasks.pop(upstream_call_id))
        return SimpleNamespace(task_id=upstream_call_id, result=lambda: task)

    def cancel(self, task_id):
        task = self.tasks.get(task_id)
        return task is not None and task.cancel()


@asynccontextmanager
async def serve(app):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", lifespan="on", ws="none"))
        running = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    await asyncio.sleep(0.01)
            yield f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        finally:
            server.should_exit = True
            await asyncio.wait_for(running, 10)


@asynccontextmanager
async def connect(url, *, token=TOKEN):
    async with httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}, trust_env=False) as http:
        async with Client(streamable_http_client(url, http_client=http), read_timeout_seconds=10) as client:
            yield client


async def exercise_mcp_concurrency():
    agent = ConcurrentAgent()
    app = create_mcp_app(agent.open, token=TOKEN, max_request_bytes=65536)
    async with serve(app) as url, AsyncExitStack() as stack:
        clients = [await stack.enter_async_context(connect(url)) for _ in range(20)]
        key = str(uuid4())
        pending = asyncio.create_task(clients[0].call_tool("investigate_knowledge", {
            "question": "blocked", "request_id": key,
        }))
        try:
            await asyncio.wait_for(agent.entered.wait(), 10)
            calls = asyncio.gather(*[
                clients[1 + index % 19].call_tool("investigate_knowledge", {"question": str(index)})
                for index in range(29)
            ])
            try:
                await asyncio.wait_for(agent.admitted.wait(), 10)
                assert len(agent.tasks) == 30 and not pending.done()
            finally:
                agent.release.set()
                regular = await calls
            assert [result.structured_content["answer"] for result in regular] == [str(i) for i in range(29)]
            assert len({result.structured_content["request_id"] for result in regular}) == 29
            duplicate = await clients[1].call_tool("investigate_knowledge", {"question": "duplicate", "request_id": key})
            assert duplicate.is_error and duplicate.content[0].text == "agent_request_in_use"
            cancelled = await clients[1].call_tool("cancel_knowledge_task", {"request_id": key})
            assert cancelled.structured_content == {"cancelled": True}
            result = await pending
            assert result.is_error and result.content[0].text == "agent_cancelled"
            await asyncio.wait_for(agent.exited.wait(), 10)
            finished = await clients[1].call_tool("cancel_knowledge_task", {"request_id": key})
            assert finished.structured_content == {"cancelled": False}
        finally:
            if not pending.done():
                agent.cancel(key)
                await asyncio.gather(pending, return_exceptions=True)
    assert agent.lifecycles == ["open", "closed"]


async def exercise_mcp_disconnect():
    agent = ConcurrentAgent()
    app = create_mcp_app(agent.open, token=TOKEN, max_request_bytes=65536)
    async with serve(app) as url, connect(url) as healthy:
        async with connect(url) as departing:
            pending = asyncio.create_task(departing.call_tool("investigate_knowledge", {"question": "blocked"}))
            await asyncio.wait_for(agent.entered.wait(), 10)
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
        try:
            await asyncio.wait_for(agent.exited.wait(), 5)
            result = await healthy.call_tool("investigate_knowledge", {"question": "after-disconnect"})
            assert result.structured_content["answer"] == "after-disconnect"
        finally:
            for key in list(agent.tasks):
                agent.cancel(key)


def test_mcp_supports_twenty_clients_and_thirty_calls():
    asyncio.run(exercise_mcp_concurrency())


def test_mcp_disconnect_releases_only_the_affected_request():
    asyncio.run(exercise_mcp_disconnect())


@pytest.mark.parametrize("bind_host", ["127.0.0.1", "192.0.2.18"])
def test_mcp_sync_requires_management_credential(tmp_path, bind_host):
    import json
    from naiyue_rag.serving.git_sync import GitSync

    sync_token = "syntheticSyncToken_" + "b" * 24

    @asynccontextmanager
    async def open_host():
        with GitSync(tmp_path, lambda job: {"outcome": "unchanged"}, lambda: None, identity="test") as sync:
            yield Agent(), "disabled", sync

    app = create_mcp_app(open_host, token=TOKEN, max_request_bytes=65536, sync_token=sync_token,
                         host=bind_host, port=8765)
    with TestClient(app, base_url=f"http://{bind_host}:8765") as client:
        def call(token, arguments):
            headers = {"Authorization": "Bearer " + token, "Accept": "application/json,text/event-stream"}
            reply = client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1,
                "method": "tools/call", "params": {"name": "sync_knowledge", "arguments": arguments}})
            return json.loads(next(line[6:] for line in reply.text.splitlines() if line.startswith("data: ")))["result"]

        denied = call(TOKEN, {})
        assert denied["isError"] and denied["content"][0]["text"] == "sync_forbidden"
        started = call(sync_token, {})["structuredContent"]
        assert started["disposition"] == "started"
        assert call(TOKEN, {"job_id": started["job_id"]})["isError"]
        status = call(sync_token, {"job_id": started["job_id"]})["structuredContent"]
        assert status["disposition"] == "status" and status["job_id"] == started["job_id"]


@pytest.mark.parametrize(("host", "port", "authority"), [
    ("192.168.12.34", 8561, "192.168.12.34:8561"),
    ("fd12:abcd::5", 8561, "[fd12:abcd::5]:8561"),
    ("192.168.12.34", 80, "192.168.12.34"),
])
def test_configured_mcp_ip_binds_and_serves_only_its_authority(tmp_path, monkeypatch, host, port, authority):
    from naiyue_rag.agent import mcp

    config = yaml.safe_load(files("naiyue_rag.resources").joinpath("config.yaml").read_text(encoding="utf-8"))
    config["service"]["access_token"] = "m" * 32
    assert config["service"]["host"] == "127.0.0.1"
    config["mcp"] = {"host": host}
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    monkeypatch.setenv(mcp.TOKEN_ENV, TOKEN)
    monkeypatch.setattr(sys, "argv", ["mcp", "--config", str(path), "--model", "chat", "--port", str(port)])
    agent = Agent()

    @asynccontextmanager
    async def open_host(settings, model_id, **options):
        assert settings.service.host == "127.0.0.1"
        yield agent, "disabled"

    listen = Mock()
    monkeypatch.setattr(mcp, "open_knowledge_agent", open_host)
    monkeypatch.setattr(uvicorn, "run", listen)
    mcp.main()
    listen.assert_called_once()
    assert (listen.call_args.kwargs["host"], listen.call_args.kwargs["port"]) == (host, port)
    app, = listen.call_args.args
    headers = {"Authorization": "Bearer " + TOKEN, "Accept": "application/json,text/event-stream"}
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    with TestClient(app, base_url="http://" + authority) as client:
        assert client.post("/mcp", json=message).status_code == 401
        wrong_token = client.post("/mcp", json=message, headers=headers | {"Authorization": "Bearer incorrect"})
        assert wrong_token.status_code == 401
        origin = client.post("/mcp", json=message, headers=headers | {"Origin": "http://" + authority})
        assert origin.status_code == 403
        duplicate_hosts = [*headers.items(), ("Host", authority), ("Host", authority)]
        assert client.post("/mcp", json=message, headers=duplicate_hosts).status_code == 403
        bare_host = f"[{host}]" if ":" in host else host
        invalid_hosts = ["127.0.0.1", "localhost:8561", "192.168.12.35:8561", f"{bare_host}:{port + 1}"]
        if port != 80:
            invalid_hosts.append(bare_host)
        for other in invalid_hosts:
            assert client.post("/mcp", json=message, headers=headers | {"Host": other}).status_code == 403
        if port == 80:
            with_port = client.post("/mcp", json=message, headers=headers | {"Host": bare_host + ":80"})
            assert with_port.status_code == 200 and "investigate_knowledge" in with_port.text
        listed = client.post("/mcp", json=message, headers=headers)
        assert listed.status_code == 200 and "investigate_knowledge" in listed.text
        result = client.post("/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "investigate_knowledge", "arguments": {"question": "查证本次改动"},
        }}, headers=headers)
        assert result.status_code == 200 and "fixture-task" in result.text
        assert agent.inputs["upstream_call_id"]


@pytest.mark.parametrize(("bind_ip", "authority", "expected_status"), [
    ("fd12:abcd::5", "[FD12:ABCD::5]:8561", 200),
    ("fd12:abcd::5", "[fd12:abcd:0000:0000:0000:0000:0000:0005]:8561", 200),
    ("::ffff:c000:212", "[::ffff:192.0.2.18]:8561", 200),
    ("::ffff:192.0.2.18", "[::ffff:c000:212]:8561", 200),
    ("fd12:abcd::5", "[FD12:ABCD::6]:8561", 403),
    ("fd12:abcd::5", "[FD12:ABCD::5%25en0]:8561", 403),
    ("fd12:abcd::5", "[FD12:ABCD::5]:8562", 403),
])
def test_mcp_ipv6_authority_requires_same_address_and_port(bind_ip, authority, expected_status):
    @asynccontextmanager
    async def open_host():
        yield Agent(), "disabled"

    app = create_mcp_app(open_host, token=TOKEN, max_request_bytes=65536, host=bind_ip, port=8561)
    headers = {"Host": authority, "Authorization": "Bearer " + TOKEN, "Accept": "application/json,text/event-stream"}
    with TestClient(app, base_url=f"http://[{bind_ip}]:8561") as client:
        reply = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers=headers)
        assert reply.status_code == expected_status
        if expected_status == 200:
            assert "investigate_knowledge" in reply.text
        else:
            assert reply.json()["code"] == "mcp_origin_denied"


def test_mcp_warmup_rejection_creates_no_task_and_id_can_retry():
    from concurrent.futures import ThreadPoolExecutor

    from naiyue_rag.serving.control import RetrievalError

    agent = Agent()
    agent.submit = Mock(wraps=agent.submit)
    detail = dict(code="retrieval_warming_up", retry_after_seconds=720,
                  estimated_remaining_seconds=720, message="知识库正在预热，预计还需 12 分钟，请届时重试。")
    warming = True

    async def admit(*args):
        if warming:
            raise RetrievalError(detail["code"], detail=detail)
        return False

    agent.admit_mcp = admit

    @asynccontextmanager
    async def open_host():
        yield agent, "disabled"

    app = create_mcp_app(open_host, token=TOKEN, max_request_bytes=65536)
    headers = {"Authorization": "Bearer " + TOKEN, "Accept": "application/json,text/event-stream"}
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
               "params": {"name": "investigate_knowledge", "arguments": {
                   "question": "TC-05", "request_id": str(uuid4())}}}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        requests = [message | {"id": index, "params": message["params"] | {"arguments": {
            "question": "TC-05", "request_id": str(uuid4())}}} for index in range(2, 31)]
        with ThreadPoolExecutor(max_workers=30) as pool:
            reports = [pool.submit(client.post, "/mcp", json=body, headers=headers)
                       for body in [message, *requests]]
            for report in reports:
                reply = report.result(timeout=10)
                frame = next(line.removeprefix("data: ") for line in reply.text.splitlines()
                             if line.startswith("data: "))
                result = json.loads(frame)["result"]
                assert result["isError"] and result["structuredContent"] == {"error": detail}
        agent.submit.assert_not_called()
        warming = False
        assert "fixture-task" in client.post("/mcp", json=message, headers=headers).text
        agent.submit.assert_called_once()


@pytest.mark.parametrize("level", ["NOTSET", "INFO"])
def test_mcp_main_embedding_logging_policy_in_fresh_process(level):
    import subprocess
    from pathlib import Path

    script = """
import logging
import os
import sys
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch

import httpx

sys.path.insert(0, sys.argv[1])
from test_knowledge_mcp import Agent, TOKEN, TestClient
from test_openai_embedding import config, payload
from naiyue_rag.agent import mcp
from naiyue_rag.core.errors import EmbeddingExecutionError
from naiyue_rag.encoding.openai_embedding import OpenAICompatibleEmbedding

os.environ.pop("OPENAI_LOG", None)
os.environ.pop("OPENAI_CUSTOM_HEADERS", None)
os.environ[mcp.TOKEN_ENV] = TOKEN
explicit = sys.argv[2] == "INFO"
logging.basicConfig(level=logging.INFO, force=True)
logger = logging.getLogger("httpx")
logger.setLevel(logging.INFO if explicit else logging.NOTSET)
attempts = []
errors = []

def respond(request):
    attempts.append(request)
    return httpx.Response(200, json=payload())

agent = Agent()
submit = agent.submit

def investigate(question, **options):
    task = submit(question, **options)

    async def result():
        try:
            with OpenAICompatibleEmbedding(config(), api_key="synthetic-key") as embedding:
                embedding.embed([question], timeout_seconds=3)
        except EmbeddingExecutionError as error:
            errors.append(error.code)
            raise
        return await task.result()

    return SimpleNamespace(task_id=task.task_id, result=result)

agent.submit = investigate

@asynccontextmanager
async def open_host(*args, **kwargs):
    yield agent, "disabled"

def serve(app, **kwargs):
    headers = {"Authorization": "Bearer " + TOKEN, "Accept": "application/json,text/event-stream"}
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "investigate_knowledge", "arguments": {"question": "fixture question"},
    }}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/mcp", json=message, headers=headers)
    assert response.status_code == 200
    if explicit:
        assert logger.level == logging.INFO
        assert errors == ["embedding_unsafe_sdk_environment"], errors
        assert not attempts
    else:
        assert logging.getLogger().level == logging.INFO
        assert not errors, errors
        assert logger.level == logging.WARNING
        assert len(attempts) == 1 and attempts[0].url.path.endswith("/embeddings")
        assert "fixture-task" in response.text

settings = SimpleNamespace(git_sync=None, monitoring=SimpleNamespace(enabled=False),
                           mcp=SimpleNamespace(host="127.0.0.1"),
                           service=SimpleNamespace(max_request_bytes=65536, shutdown_timeout_seconds=1))
sys.argv = ["mcp", "--config", "fixture", "--model", "chat", "--port", "8561"]
with patch.object(mcp, "load_application_settings", return_value=settings), \
     patch.object(mcp, "open_knowledge_agent", open_host), \
     patch("uvicorn.run", side_effect=serve), \
     patch.object(httpx, "HTTPTransport", side_effect=lambda **kwargs: httpx.MockTransport(respond)):
    mcp.main()
"""
    run = subprocess.run(
        [sys.executable, "-c", script, str(Path(__file__).resolve().parent), level],
        capture_output=True, text=True, timeout=30,
    )
    assert run.returncode == 0, run.stdout + run.stderr


def test_mcp_caller_timeout_covers_admission():
    from naiyue_rag.agent.runtime import KnowledgeAgentService

    agent = Agent()
    agent._timeout = 10
    agent._max_input = 1024
    agent._mcp_timeout = KnowledgeAgentService._mcp_timeout.__get__(agent)
    agent.submit = Mock(wraps=agent.submit)

    async def blocked(*args):
        await asyncio.Event().wait()

    agent.admit_mcp = blocked

    @asynccontextmanager
    async def open_host():
        yield agent, "disabled"

    app = create_mcp_app(open_host, token=TOKEN, max_request_bytes=65536)
    headers = {"Authorization": "Bearer " + TOKEN, "Accept": "application/json,text/event-stream"}
    request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "investigate_knowledge",
        "arguments": {"question": "TC-05", "timeout_seconds": 0.1},
    }}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.post("/mcp", json=request, headers=headers)
        assert "agent_timeout" in response.text
        agent.submit.assert_not_called()

        async def ready(*args):
            return False

        agent.admit_mcp = ready
        request["params"]["arguments"]["timeout_seconds"] = 2.5
        assert "fixture-task" in client.post("/mcp", json=request, headers=headers).text
        assert 0 < agent.inputs["timeout_seconds"] < 2.5
