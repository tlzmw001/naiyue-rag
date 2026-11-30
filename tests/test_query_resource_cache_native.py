"""Real Chroma/BM25 reuse, isolated from process-wide test doubles."""
import json
import os
from pathlib import Path
import subprocess
import sys


def native(root):
    import httpx
    from naiyue_rag import load_application_settings
    from naiyue_rag.runtime import ApplicationRuntime
    from test_storage_bundle import ingredients
    from test_model_registry import settings_at
    from test_application_settings import write
    from test_openai_embedding import payload
    import naiyue_rag.storage.artifact_bundle_v2 as bundle
    ingredients(root)
    cfg = settings_at(root)
    data = cfg.to_dict()
    data['rerank']['backend'] = 'none'
    data['rerank']['model'] = None
    write(root / 'config.yaml', data)
    cfg = load_application_settings(root / 'config.yaml')
    httpx.HTTPTransport = lambda **kwargs: httpx.MockTransport(
        lambda request: httpx.Response(200, json=payload(len(json.loads(request.content)['input']))))
    with ApplicationRuntime(cfg) as runtime:
        runtime.ingest(expected_revision=0)
        first = runtime.query('feature_x')
        assert runtime._resources.values, 'native reads changed artifact state during query'
        calls = []
        original = bundle.prepare_knowledge_base
        def tracked(*args, **kwargs):
            calls.append(1)
            return original(*args, **kwargs)
        bundle.prepare_knowledge_base = tracked
        second = runtime.query('feature_x')
        assert second['evidence'] == first['evidence']
        assert calls == [], len(calls)
        assert runtime._resources.values
    bundle.prepare_knowledge_base = original
    from naiyue_rag.serving import RetrievalService
    from naiyue_rag.core.candidate_trace import stage_observer
    from naiyue_rag.serving.resources import VersionResources
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    requests = []
    audits = []
    def model_reply(request):
        requests.append(request)
        return httpx.Response(200, json=payload(1))
    httpx.HTTPTransport = lambda **kwargs: httpx.MockTransport(model_reply)
    original_create = VersionResources._create
    def counted_create(self, manager, active):
        audits.append(active.revision)
        return original_create(self, manager, active)
    VersionResources._create = counted_create
    with RetrievalService(cfg) as service:
        service.start_warmup("http")
        service._warmup.thread.join(15)
        assert service.warmup_status()["state"] == "ready", service.warmup_status()
        assert service.warmup_status()["slots_ready"] == 2
        pipelines = [slot._pipeline for slot in service._engine._slots]
        assert all(pipeline is not None for pipeline in pipelines)
        assert len(audits) == 1 and not requests
        both = Barrier(2)
        for pipeline in pipelines:
            query = pipeline.query
            def run(*args, original=query, **kwargs):
                both.wait(5)
                return original(*args, **kwargs)
            pipeline.query = run
        with ThreadPoolExecutor(max_workers=2) as pool:
            runs = [pool.submit(service.query, "feature_x") for _ in pipelines]
            assert all(run.result(timeout=10)["evidence"] == first["evidence"] for run in runs)
        assert len(audits) == 1 and len(requests) == 2
        assert [slot._pipeline for slot in service._engine._slots] == pipelines

        # A real retrieval after startup preserves the HTTP diagnostic in the stage observer.
        for pipeline in pipelines:
            del pipeline.query
        def disconnected(request):
            raise httpx.RemoteProtocolError("private response", request=request)
        for slot in service._engine._slots:
            slot._provider._transport.transport.handler = disconnected
        import asyncio
        from naiyue_rag.agent.trace_observation import retrieval_observer
        from naiyue_rag.storage.trace_store import TraceReader
        from naiyue_rag.trace.writer import TraceWriter

        path = root / "diagnostic.sqlite3"

        async def record_failure():
            async with TraceWriter(path, cfg.trace) as writer:
                task = writer.start("connection-failure", "feature_x", "")
                tool = task.observe("tool_request")
                assert tool is not None
                token = stage_observer.set(retrieval_observer(task, tool))
                try:
                    try:
                        service.query("feature_x")
                    except ValueError:
                        pass
                    else:
                        raise AssertionError("query succeeded despite connection failure")
                finally:
                    stage_observer.reset(token)
                assert await task.finish("failed") == "complete"

        asyncio.run(record_failure())
        archive = TraceReader(path).read_task("connection-failure")
        diagnostic = next(event["data"] for event in archive["events"] if event["kind"] == "query_encoding_failed")
        assert "private response" not in json.dumps(archive)
        assert diagnostic == dict(stage="dense", error_code="embedding_connection_failed", attempted_requests=1,
                                  http_status=None, transport_error_type="RemoteProtocolError"), diagnostic
    print(json.dumps(dict(status='passed', warm_corpus_replays=len(calls), evidence=len(first['evidence']))))


def test_real_indexes_reuse_warm_version(tmp_path):
    project = Path(__file__).resolve().parents[1]
    script = """
import sys
from pathlib import Path
sys.path[:0]=[sys.argv[1],str(Path(sys.argv[1])/'tests')]
from test_query_resource_cache_native import native
native(Path(sys.argv[2]))
"""
    child = subprocess.run([sys.executable, '-I', '-c', script, str(project), str(tmp_path)],
                           cwd=tmp_path, env={'HOME': str(tmp_path), 'PATH': os.defpath, 'OMP_NUM_THREADS': '1'},
                           text=True, capture_output=True, timeout=90)
    assert child.returncode == 0, child.stderr
    assert json.loads(child.stdout)['warm_corpus_replays'] == 0
