import asyncio
from dataclasses import replace
import socket
import subprocess
import threading

from naiyue_rag.core.git_sync_settings import GitSyncSettings
from naiyue_rag.core.errors import StorageError
from naiyue_rag.ingestion.git_source import GitSource
from naiyue_rag.ingestion.pipeline import IngestionPipeline
from naiyue_rag.serving import RetrievalService
from naiyue_rag.storage.document_manager import DocumentManager
from test_application_runtime import runtime_job, native_query, offline, safe_ambient
from test_git_sync import _finished

_CONNECT = socket.socket.connect


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args], stderr=subprocess.PIPE).decode().strip()


def repository(tmp_path, *, count=2):
    remote = tmp_path / "remote.git"
    remote.mkdir()
    git(remote, "init", "--bare", "--initial-branch=main")
    author = tmp_path / "author"
    git(tmp_path, "clone", str(remote), str(author))
    git(author, "config", "user.name", "Test Author")
    git(author, "config", "user.email", "test@example.invalid")
    (author / "docs").mkdir()
    for name in ["one", "two", *(f"unchanged-{i:02}" for i in range(count-2))]:
        (author / "docs" / f"{name}.md").write_text(f"# {name}\n\nfeature_x test {name}\n")
    newer(author, "initial")
    checkout = tmp_path / "mirror"
    git(tmp_path, "clone", str(remote), str(checkout))
    return author, checkout


def newer(author, message):
    git(author, "add", ".")
    git(author, "commit", "-m", message)
    git(author, "push", "origin", "main")
    return git(author, "rev-parse", "HEAD")


def test_real_git_sync_noop_update_rename_delete_failure(runtime_job, tmp_path, monkeypatch):
    _, seen, settings = runtime_job
    author, checkout = repository(tmp_path, count=100)
    git_settings = GitSyncSettings(str(checkout), "origin", "main", "docs")
    settings = replace(settings, git_sync=git_settings)
    blobs, candidates = [], []
    read_blob = GitSource.blob
    build = IngestionPipeline._build_candidate
    audit = DocumentManager._audit
    audits = []
    inside, release = threading.Event(), threading.Event()

    def track_blob(self, job, oid):
        blobs.append(oid)
        return read_blob(self, job, oid)

    def track_build(self, documents, **options):
        candidates.append(options["encode_document_ids"])
        if len(candidates) == 2:
            inside.set()
            assert release.wait(20)
        return build(self, documents, **options)

    def track_audit(self, bundle_id, *args):
        audits.append(bundle_id)
        return audit(self, bundle_id, *args)

    def commit_then_lose_acknowledgement(self, connection):
        active = self.current(connection)
        connection.execute("COMMIT")
        if active is not None and active.revision == 2:
            raise StorageError("catalog_commit_uncertain")

    monkeypatch.setattr(GitSource, "blob", track_blob)
    monkeypatch.setattr(IngestionPipeline, "_build_candidate", track_build)
    from naiyue_rag.storage.index_catalog import IndexCatalog
    monkeypatch.setattr(DocumentManager, "_audit", track_audit)
    monkeypatch.setattr(IndexCatalog, "_commit", commit_then_lose_acknowledgement)
    (checkout / "docs" / "one.md").write_text("uncommitted local content")

    async def run():
        with RetrievalService(settings) as retrieval:
            async with retrieval.open_git_sync() as sync:
                # Renames and deletions still rebuild the native indexes on slower CI runners.
                def completed():
                    receipt = sync.request_sync()
                    row = _finished(sync, receipt["job_id"], timeout=60)
                    assert row["state"] == "succeeded", row
                    return row

                first = completed()
                assert first["revision"] == 1 and first["encoded"] == 100
                assert audits.count(first["bundle_id"]) == 1
                initial_calls = len(seen)
                assert initial_calls > 0 and len(blobs) == 100
                assert completed()["outcome"] == "unchanged"
                (author / "README.txt").write_text("unrelated commit")
                sha = newer(author, "unrelated")
                same = completed()
                assert same["target_commit"] == sha and same["revision"] == 1
                assert len(seen) == initial_calls and len(blobs) == 100 and len(candidates) == 1
                (author / "docs" / "one.md").write_text("# Changed\n\nfeature_x changed\n")
                sha = newer(author, "change one")
                started = sync.request_sync()
                try:
                    assert inside.wait(20)
                    original_paths = {row["source_path"] for row in retrieval.documents(expected_revision=1)["documents"]}
                    assert len(original_paths) == 100 and {"one.md", "two.md"} <= original_paths
                    assert sync.request_sync()["job_id"] == started["job_id"]
                finally:
                    release.set()
                changed = _finished(sync, started["job_id"], timeout=60)
                assert changed["state"] == "succeeded" and changed["error_code"] is None
                assert changed["target_commit"] == sha and changed["revision"] == 2
                assert changed["encoded"] == 1 and len(blobs) == 101 and len(candidates[-1]) == 1

                (author / "docs" / "one.md").rename(author / "docs" / "renamed.md")
                newer(author, "rename one")
                renamed = completed()
                assert (renamed["added"], renamed["removed"], renamed["encoded"]) == (1, 1, 1)
                assert {row["source_path"] for row in retrieval.documents()["documents"]} == (
                    original_paths - {"one.md"} | {"renamed.md"})

                for source in (author / "docs").glob("*.md"):
                    source.unlink()
                newer(author, "remove the empty source tree")
                removed = completed()
                assert removed["removed"] == 100 and removed["encoded"] == 0
                assert retrieval.documents()["documents"] == []

                (tmp_path / "remote.git").rename(tmp_path / "offline.git")
                failed = _finished(sync, sync.request_sync()["job_id"])
                assert failed["state"] == "failed" and failed["error_code"] == "sync_git_failed"
                assert retrieval.documents()["active"]["revision"] == removed["revision"]

    asyncio.run(run())
    assert (checkout / "docs" / "one.md").read_text() == "uncommitted local content"


def test_rag_only_lifespan_starts_timer_but_temporary_service_does_not(runtime_job, tmp_path):
    import time
    from starlette.testclient import TestClient
    from naiyue_rag.service import create_service
    from naiyue_rag.storage.index_catalog import IndexCatalog

    _, _, settings = runtime_job
    _, checkout = repository(tmp_path)
    settings = replace(settings, git_sync=GitSyncSettings(str(checkout), "origin", "main", "docs", 1))
    catalog = IndexCatalog(settings.storage)
    with TestClient(create_service(settings, start_git_sync=False), base_url="http://127.0.0.1"):
        assert not (catalog.path.parent / "git-sync.sqlite3").exists()
    with TestClient(create_service(settings), base_url="http://127.0.0.1"):
        deadline = time.monotonic() + 20
        while catalog.read() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert catalog.read().revision == 1


def test_mcp_host_syncs_real_git_and_keeps_task_after_client_disconnect(runtime_job, tmp_path, monkeypatch):
    from contextlib import asynccontextmanager
    from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
    from langchain_core.messages import AIMessage
    from naiyue_rag.agent.host import open_knowledge_agent
    from naiyue_rag.agent.mcp import create_mcp_app
    from test_knowledge_mcp import connect, serve, TOKEN

    _, _, settings = runtime_job
    def loopback_only(sock, address):
        assert address[0] == "127.0.0.1"
        return _CONNECT(sock, address)

    monkeypatch.setattr(socket.socket, "connect", loopback_only)
    author, checkout = repository(tmp_path)
    sha = git(author, "rev-parse", "HEAD")
    settings = replace(settings, git_sync=GitSyncSettings(str(checkout), "origin", "main", "docs"),
                       warmup=replace(settings.warmup, enabled=False))
    entered, release = threading.Event(), threading.Event()
    read = GitSource.blob

    def held_blob(self, job, oid):
        entered.set()
        assert release.wait(15)
        return read(self, job, oid)

    monkeypatch.setattr(GitSource, "blob", held_blob)

    class Model(FakeMessagesListChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    @asynccontextmanager
    async def open_model(registry, model_id):
        yield Model(responses=[
            AIMessage(content="", tool_calls=[
                dict(name="find_documents", args={"term": "one"}, id="find", type="tool_call"),
            ]),
            AIMessage(content='匹配需求 one\nSOURCES: ["one.md"]'),
        ])

    async def run():
        sync_token = "syntheticSyncToken_" + "b" * 24
        app = create_mcp_app(lambda: open_knowledge_agent(settings, "reranker",
                             model_opener=open_model, serve_git_sync=True),
                             token=TOKEN, max_request_bytes=65536, sync_token=sync_token)
        async with serve(app) as url:
            try:
                async with connect(url, token=sync_token) as first:
                    reply = await first.call_tool("sync_knowledge")
                    started = reply.structured_content
                    assert started["disposition"] == "started"
                    assert await asyncio.to_thread(entered.wait, 10)
                async with connect(url, token=sync_token) as second:
                    reply = await second.call_tool("sync_knowledge")
                    assert reply.structured_content["disposition"] == "joined"
                    assert reply.structured_content["job_id"] == started["job_id"]
                    release.set()
                    async with asyncio.timeout(15):
                        while True:
                            reply = await second.call_tool("sync_knowledge", {"job_id": started["job_id"]})
                            result = reply.structured_content
                            if result["state"] == "succeeded":
                                break
                            assert result["state"] in {"accepted", "running", "publishing"}, result
                            await asyncio.sleep(.02)
                    assert result["revision"] == 1 and result["target_commit"] == sha
                async with connect(url) as reader:
                    reply = await reader.call_tool("investigate_knowledge", {"question": "Which document?"})
                    assert not reply.is_error
                    assert reply.structured_content["answer"] == "匹配需求 one"
                    assert reply.structured_content["sources"] == [{"title": "one", "path": "docs/one.md"}]
            finally:
                release.set()

    asyncio.run(run())


def test_same_git_commit_still_rebuilds_when_index_configuration_changes(runtime_job, tmp_path):
    _, seen, settings = runtime_job
    _, checkout = repository(tmp_path)
    settings = replace(settings, git_sync=GitSyncSettings(str(checkout), "origin", "main", "docs"))

    async def sync_once(configuration):
        with RetrievalService(configuration) as retrieval:
            async with retrieval.open_git_sync() as sync:
                started = sync.request_sync()
                result = _finished(sync, started["job_id"])
                assert result["state"] == "succeeded", result
                return result

    first = asyncio.run(sync_once(settings))
    after_first = len(seen)
    settings = replace(settings, bm25=replace(settings.bm25, b=0.45))
    index_only = asyncio.run(sync_once(settings))
    assert index_only["target_commit"] == first["target_commit"]
    assert index_only["revision"] == 2 and index_only["encoded"] == 0
    assert len(seen) == after_first
    settings = replace(settings, ingestion=replace(settings.ingestion, chunk_size=1100))
    reencoded = asyncio.run(sync_once(settings))
    assert reencoded["target_commit"] == first["target_commit"]
    assert reencoded["revision"] == 3 and reencoded["encoded"] == 2
    assert len(seen) > after_first


def test_git_manifest_ignores_non_markdown_filename_encoding(tmp_path):
    from types import SimpleNamespace

    checkout = tmp_path / "raw-tree"
    checkout.mkdir()
    git(checkout, "init")
    oid = subprocess.check_output(["git", "-C", str(checkout), "hash-object", "-w", "--stdin"],
                                  input=b"# markdown").strip()
    tree = subprocess.check_output(["git", "-C", str(checkout), "mktree", "-z"],
                                   input=b"100644 blob " + oid + b"\tgood.md\0" +
                                   b"100644 blob " + oid + b"\timage-\xff.png\0").decode().strip()
    settings = GitSyncSettings(str(checkout), "origin", "main", ".")
    source = GitSource(settings, 10, SimpleNamespace(
        max_file_bytes=1024, max_documents=2, max_bundle_bytes=4096,
    ))
    job = SimpleNamespace(stop=threading.Event())
    assert source.manifest(job, tree, tracked=False) == {"good.md": oid.decode()}


def test_git_sync_empty_document_does_not_count_as_encoded(runtime_job, tmp_path):
    _, seen, settings = runtime_job
    author, checkout = repository(tmp_path)
    settings = replace(settings, git_sync=GitSyncSettings(str(checkout), "origin", "main", "docs"))
    async def check():
        with RetrievalService(settings) as s:
            async with s.open_git_sync() as sync:
                def run():
                    return _finished(sync, sync.request_sync()['job_id'])
                initial=run()
                calls=len(seen)
                (author/'docs'/'empty.md').write_text('')
                newer(author,'add empty md')
                done=run()
                assert done['state'] == 'succeeded' and done['added'] == 1
                assert done['encoded'] == 0 and len(seen) == calls
    asyncio.run(check())


def test_git_sync_rechecks_read_limits_after_restart(runtime_job,tmp_path):
    from pathlib import Path

    _, _, settings=runtime_job
    _, checkout=repository(tmp_path,count=48)
    settings=replace(settings,git_sync=GitSyncSettings(str(checkout),'origin','main','docs'))
    async def once(s):
        with RetrievalService(s) as svc:
            async with svc.open_git_sync() as sync:
                row=_finished(sync,sync.request_sync()['job_id'])
                try:
                    count=len(svc.documents()['documents'])
                except Exception as exc:
                    count=exc.code
                return row, count
    r,out=asyncio.run(once(settings))
    assert r['state']=='succeeded',r
    directory=next(Path(settings.storage.storage_root).rglob(r['bundle_id']))
    sizes=[p.stat().st_size for p in directory.iterdir()]
    largest=max(max(sizes),settings.storage.max_manifest_bytes)
    assert sum(sizes)>largest
    cfg=replace(settings,storage=replace(settings.storage,max_file_bytes=largest))
    r,out=asyncio.run(once(cfg))
    assert r['state']=='succeeded',r
    cfg=replace(cfg,storage=replace(cfg.storage,max_bundle_bytes=largest))
    r,out=asyncio.run(once(cfg))
    assert r['state'] == 'failed' and out == 'bundle_limit_exceeded'


def test_git_manifest_excludes_marked_evaluation_subtree(tmp_path):
    from types import SimpleNamespace

    root = tmp_path / "git-evaluation"
    root.mkdir()
    git(root, "init")
    (root / "evaluation").mkdir()
    (root / "evaluation/.naiyue-evaluation").touch()
    (root / "evaluation/reports").mkdir()
    (root / "evaluation/reports/report.md").write_text("# offline review")
    (root / "materials/knowledge").mkdir(parents=True)
    (root / "materials/.naiyue-evaluation-materials").touch()
    (root / "materials/knowledge/doc.md").write_text("# source for evaluation")
    (root / "kb.md").write_text("# actual knowledge")
    git(root, "add", ".")
    tree = git(root, "write-tree").strip()
    source = GitSource(GitSyncSettings(str(root), "origin", "main", "."), 10, SimpleNamespace(
        max_file_bytes=1024, max_documents=1, max_bundle_bytes=4096,
    ))
    job = SimpleNamespace(stop=threading.Event())
    assert set(source.manifest(job, tree, tracked=False)) == {"kb.md"}
    source.settings = replace(source.settings, source_directory="evaluation/reports")
    assert source.manifest(job, tree, tracked=False) == {}
    source.settings = replace(source.settings, source_directory="materials/knowledge")
    assert set(source.manifest(job, tree, tracked=False)) == {"doc.md"}


def test_git_command_budget_is_independent_of_http(runtime_job):
    from naiyue_rag.serving.git_sync_host import GitIngestion
    from naiyue_rag.core.model_registry import load_model_registry

    _, _, settings = runtime_job
    settings = replace(settings,
                       service=replace(settings.service, request_timeout_seconds=14_400),
                       git_sync=GitSyncSettings(".", "origin", "main", ".", git_timeout_seconds=3))
    ingestion = GitIngestion(settings, None, load_model_registry(settings), None)
    assert ingestion.git.timeout == 3
    different_budget = replace(settings, git_sync=replace(settings.git_sync, git_timeout_seconds=17))
    assert ingestion.source == GitIngestion(different_budget, None, load_model_registry(settings), None).source
    from naiyue_rag.core.encoding_settings import digest
    assert ingestion.source == digest(dict(repository_path=".", remote="origin", branch="main", source_directory="."))
    policy = replace(settings, git_sync=replace(settings.git_sync, keep_versions=1, warmup_query="test"))
    assert ingestion.source == GitIngestion(policy, None, load_model_registry(settings), None).source
