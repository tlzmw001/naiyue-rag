"""Compare one direct answer with a knowledge Agent given identical initial evidence."""

import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from importlib.resources import files
import json
import logging
from pathlib import Path
import time
from uuid import uuid4

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langsmith import tracing_context

from ..agent.model import open_agent_model
from ..agent.runtime import KnowledgeAgentService
from ..agent.sources import finalize_answer, remember_titles
from ..serving import RetrievalService
from ..serving.knowledge_access import LocalKnowledgeAccess
from ..storage.index_catalog import IndexCatalog
from ..storage.trace_store import TraceReader
from ..trace.writer import TraceWriter
from .evaluation_dataset import scenarios, sha, write_rows
from .evaluation_inputs import EvaluationError, digest
from .evaluation_report import write_json
from .evaluation_run import _output_directory
from .evaluation_stages import attachment_text, bind_index, isolated, search


LOGGER = logging.getLogger(__name__)


@asynccontextmanager
async def model_session(registry, model_id, catalog_path):
    if catalog_path is None:
        async with open_agent_model(registry, model_id) as model:
            yield model
        return
    try:
        from naiyue_test_agent.model_access import load_model_catalog
    except ImportError:
        raise EvaluationError("evaluation_main_agent_loader_unavailable") from None
    catalog = load_model_catalog(Path(catalog_path))
    try:
        yield catalog.get(model_id)
    finally:
        await catalog.aclose()


def observed_messages():
    observations, seen = [], set()

    def observe(round_number, messages):
        visible = []
        for message in messages:
            if not isinstance(message, ToolMessage):
                continue
            identity = (message.id, message.tool_call_id)
            visible.append(list(identity))
            if identity in seen:
                continue
            seen.add(identity)
            try:
                body = json.loads(message.content)
                projection = {key: body[key] for key in
                    ("status", "evidence", "items", "span", "document_id", "source_path",
                     "source_sha256", "text", "content", "code") if key in body}
            except (TypeError, ValueError):
                projection = None
            observations.append(dict(kind="tool", identity=list(identity), name=message.name,
                                     status=message.status, projection=projection))
        observations.append(dict(kind="model_input", round=round_number, tools=visible))

    return observations, observe


async def attempt(call, seconds):
    start = time.monotonic()
    try:
        async with asyncio.timeout(seconds):
            result = await call()
    except TimeoutError:
        result = dict(run_status="timeout", stop_reason="evaluation_timeout")
    except Exception as error:
        code = getattr(error, "code", None)
        if code is None and error.args and error.args[0] in (
                "agent_input_limit", "agent_answer_limit", "agent_empty_answer"):
            code = error.args[0]
        LOGGER.warning("evaluation_arm_failed code=%s", code or type(error).__name__)
        result = dict(run_status="error", stop_reason=code or type(error).__name__)
    return result | dict(elapsed_seconds=time.monotonic() - start)



async def wait_archive(path, task_id, seconds):
    started = time.monotonic()
    deadline = started + seconds
    reader = TraceReader(path)
    state = "pending"
    while state == "pending":
        try:
            observed = reader.read_task(task_id)["archive_status"]
            state = "pending" if observed == "recording" else observed
        except ValueError as error:
            if str(error) != "trace_task_not_found":
                LOGGER.warning("evaluation_archive_unavailable error_type=%s", type(error).__name__)
                state = "unavailable"
        remaining = deadline - time.monotonic()
        if state == "pending" and remaining > 0:
            await asyncio.sleep(min(0.05, remaining))
        else:
            break
    return dict(archive_status=state, archive_observed_seconds=time.monotonic() - started)


async def paired(settings, corpus_file, corpus, active, task, model_id, catalog, reference, path, meta):
    budgets = settings.agent.parameters(settings.retrieval.request_timeout_seconds)
    seconds = budgets["timeout_seconds"]
    meta.update(agent=budgets, agent_timeout_source="agent" if settings.agent.timeout_seconds is not None else "retrieval")
    prompt = files("naiyue_rag.agent").joinpath("knowledge.md").read_text(encoding="utf-8")
    skill = files("naiyue_rag.agent").joinpath("skills/testing-knowledge/SKILL.md").read_text(encoding="utf-8")
    question = task["query"]
    attachment = attachment_text(corpus_file, corpus, task.get("attachment_ref"))
    filters = {key: task[key] for key in ("scope_document_ids", "exclude_document_ids") if key in task}
    request = {"query": question, **filters}
    meta.update(question_sha256=sha(question.encode()), attachment_sha256=sha(attachment.encode()),
                prompt_sha256=sha(prompt.encode()), skill_sha256=sha(skill.encode()),
                request_sha256=digest(request), timeout_seconds=seconds)
    observations, observe = observed_messages()
    single_counts = dict(model_attempts=0, model_responses=0)
    async with AsyncExitStack() as stack:
        runtime = stack.enter_context(RetrievalService(settings))
        access = LocalKnowledgeAccess(runtime, capture_candidates=True)
        started = time.monotonic()
        try:
            seed, trace = await search(access, dict(request=request, query=question), active)
        except Exception as error:
            for arm in ("single", "multi"):
                write_json(path / f"{arm}.json", dict(run_status="error", stop_reason="seed_failed"))
            meta.update(status="seed_failed", error=getattr(error, "code", type(error).__name__))
            return 2
        meta["seed_seconds"] = time.monotonic() - started
        content = {key: seed[key] for key in ("status", "evidence", "omitted")}
        serialized = json.dumps(content, ensure_ascii=False)
        meta["seed_sha256"] = sha(serialized.encode())
        write_json(path / "seed.json", dict(question=question, attachment=attachment,
            evidence=content, serialized=serialized, sha256=meta["seed_sha256"]))
        write_rows(path / "seed-stages.jsonl", [dict(id=task["id"],
                                                    request_sha256=meta["request_sha256"], **trace)])
        shared = attachment + "\n\n下方是已执行的首轮检索交付，供查证。\n" + serialized
        model = await stack.enter_async_context(model_session(runtime.registry, model_id, catalog))
        meta["model_adapter"] = type(model).__name__
        meta["model_name"] = getattr(model, "model_name", None)
        meta["generation"] = {key: getattr(model, key, None) for key in ("temperature", "max_tokens")}
        writer = None
        trace_path = path / "trace.sqlite3"
        if settings.trace.enabled:
            writer = await stack.enter_async_context(TraceWriter(trace_path, settings.trace))
        agent = KnowledgeAgentService(model, access, trace_writer=writer, **budgets,
                                      trace_configuration=meta["configuration"], model_input_observer=observe)
        stack.push_async_callback(agent.aclose)

        async def single(material, counts, evidence):
            if len(question.encode()) + len(material.encode()) > budgets["max_input_bytes"]:
                raise EvaluationError("agent_input_limit")
            message = HumanMessage(content=json.dumps(dict(question=question, attachment=material), ensure_ascii=False))
            counts["model_attempts"] += 1
            with tracing_context(enabled=False):
                response = await model.ainvoke([SystemMessage(content=prompt + "\n" + skill), message])
            counts.update(model_responses=1, usage=response.usage_metadata)
            titles = {}
            remember_titles(titles, "search_knowledge", {"evidence": evidence})
            return dict(run_status="completed", usage=response.usage_metadata,
                        **finalize_answer(response.text, titles, budgets["max_answer_bytes"]),
                        archive_status="not_applicable")

        async def multi():
            handle = agent.submit(question, attachment=shared, expected_revision=active["revision"],
                                  timeout_seconds=seconds, upstream_run_id=meta["run_id"],
                                  trusted_seed=content["evidence"], **filters)
            meta["agent_task_id"] = handle.task_id
            return await handle.result()

        arms = [("single", lambda: single(shared, single_counts, content["evidence"])), ("multi", multi)]
        if int(digest(task["id"])[-1], 16) % 2:
            arms.reverse()
        outcomes = {}
        for name, call in arms:
            outcomes[name] = await attempt(call, seconds)
            if name == "single":
                outcomes[name].update(single_counts)
            write_json(path / f"{name}.json", outcomes[name])
            if name == "multi" and writer and meta.get("agent_task_id"):
                meta.update(await wait_archive(trace_path, meta["agent_task_id"], min(5, seconds)))
        if reference:
            raw = Path(reference).read_bytes()
            # Reference files identify exact excerpts in the frozen corpus.
            excerpts = json.loads(raw)
            material_root = Path(corpus_file).resolve().parent
            from .evaluation_dataset import child, verified
            from .evaluation_score import validate_range
            sources = {(row["source_path"], row["source_sha256"]): verified(
                child(material_root, "knowledge/" + row["source_path"]).read_bytes(),
                row["source_sha256"]).decode() for row in corpus["sources"]}
            for entry in excerpts:
                validate_range(tuple(entry[key] for key in
                    ("source_path", "source_sha256", "start_char", "end_char")), sources, entry["quote"])
            meta["reference_sha256"] = sha(raw)
            write_json(path / "reference.json", await attempt(
                lambda: single(attachment + "\n\n" + json.dumps([{key: item[key] for key in ("source_path", "quote")}
                                            for item in excerpts], ensure_ascii=False),
                               dict(model_attempts=0), excerpts), seconds))
        write_rows(path / "observations.jsonl", observations)

    if writer and meta.get("agent_task_id"):
        try:
            archived = TraceReader(trace_path).read_task(meta["agent_task_id"])
        except ValueError as error:
            LOGGER.warning("evaluation_archive_unavailable error_type=%s", type(error).__name__)
            meta["archive_status"] = "unavailable"
        else:
            meta["archive_final_status"] = archived["archive_status"]
            write_rows(path / "trajectory.jsonl", [dict(event_id=e["event_id"], kind=e["kind"],
                parent=e.get("parent_id"), state=e["state"], data=e["data"])
                for e in archived["events"]])
    elif not settings.trace.enabled:
        meta["archive_status"] = "disabled"
    meta["arms"] = {name: result["run_status"] for name, result in outcomes.items()}
    latest = IndexCatalog(settings.storage).read()
    if latest is None or latest.to_dict() != active:
        meta.update(status="aborted", error="evaluation_version_changed")
        return 2
    meta["status"] = "completed" if set(meta["arms"].values()) == {"completed"} else "partial"
    return 0 if meta["status"] == "completed" else 2


def run_pair(settings, scenario_file, task_id, corpus_file, model_id, output, catalog=None, reference=None):
    settings = isolated(settings)
    from .curation_publish import version_for_input
    dataset_version = version_for_input(scenario_file)
    if dataset_version and version_for_input(corpus_file) != dataset_version:
        raise EvaluationError("curation_corpus_version_mismatch")
    task = scenarios(scenario_file).get(task_id)
    if task is None:
        raise EvaluationError("evaluation_unknown_task")
    corpus, active, bundle, config = bind_index(settings, corpus_file)
    if task["corpus_ref"] != corpus["corpus_ref"]:
        raise EvaluationError("evaluation_corpus_mismatch")
    requested = Path(output).expanduser().resolve()
    workspace = Path(settings.config_path).parent.resolve()
    if settings.trace.enabled and (requested == workspace or not requested.is_relative_to(workspace)):
        raise EvaluationError("evaluation_workspace_invalid")
    path = _output_directory(output, settings)
    meta = dict(schema_version=1, run_id=uuid4().hex, task_id=task_id, model_id=model_id,
                corpus_ref=corpus["corpus_ref"], sources_sha256=digest(sorted(corpus["sources"], key=lambda row: row["source_path"])),
                active=active, configuration=config, status="running",
                probe_request_sha256=task.get("probe_request_sha256", {}),
                **{key: task[key] for key in ("family", "split", "source", "probe_ids")})
    if dataset_version:
        meta["dataset_version_digest"] = dataset_version
    write_json(path / "pair.json", meta)
    try:
        source_locations = {}
        for doc in bundle.documents:
            offsets = doc.metadata["line_starts"]
            lines = [doc.text[a:b] for a, b in zip(offsets, [*offsets[1:], len(doc.text)])]
            source_locations[doc.metadata["source_path"]] = dict(sha256=doc.metadata["source_sha256"],
                characters=len(doc.text), line_starts=offsets,
                line_endings=[len(line) - len(line.rstrip("\r\n")) for line in lines])
        write_json(path / "source-locations.json", source_locations)
        return asyncio.run(paired(settings, corpus_file, corpus, active, task, model_id, catalog,
                                  reference, path, meta))
    finally:
        if meta["status"] == "running":
            meta["status"] = "aborted"
        write_json(path / "pair.json", meta)
