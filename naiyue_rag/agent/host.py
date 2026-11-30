"""Own the model, retrieval service, Agent and archive for one host lifetime."""

from contextlib import AsyncExitStack, asynccontextmanager
import logging
import sqlite3

from ..serving import RetrievalService
from ..serving.knowledge_access import LocalKnowledgeAccess
from ..trace.writer import TraceWriter
from .model import open_agent_model
from .runtime import KnowledgeAgentService

LOGGER = logging.getLogger(__name__)


@asynccontextmanager
async def open_knowledge_agent(settings, model_id, *, capture_candidates=False, model_opener=open_agent_model,
                               serve_git_sync=False):
    async with AsyncExitStack() as stack:
        retrieval = stack.enter_context(RetrievalService(settings))
        model = await stack.enter_async_context(model_opener(retrieval.registry, model_id))
        writer = None
        archive_status = "disabled"
        if settings.trace.enabled:
            try:
                writer = await stack.enter_async_context(TraceWriter(
                    settings.trace.path_at(settings.data_root), settings.trace))
            except (OSError, ValueError, sqlite3.Error) as exc:
                LOGGER.error("trace_open_failed error_type=%s", type(exc).__name__)
                archive_status = "unavailable"
        access = LocalKnowledgeAccess(retrieval, capture_candidates=capture_candidates)
        configuration = {name: getattr(settings, name).to_dict() for name in
                         ("ingestion", "encoding", "sparse", "hybrid", "rerank", "evidence", "retrieval")}
        agent = KnowledgeAgentService(model, access, trace_writer=writer, trace_configuration=configuration,
                                      **settings.agent.parameters())
        stack.push_async_callback(agent.aclose)
        if serve_git_sync:
            retrieval.start_warmup("mcp")
            sync = await stack.enter_async_context(retrieval.open_git_sync())
            yield agent, archive_status, sync
        else:
            yield agent, archive_status
