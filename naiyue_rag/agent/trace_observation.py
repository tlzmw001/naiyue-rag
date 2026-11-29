"""Record Agent call metadata and RAG stage evidence."""

from asyncio import CancelledError
import json
import logging
import time

from langchain_core.messages import AIMessage, ToolMessage

from ..core.candidate_trace import stage_observer
from ..trace.writer import payload

LOGGER = logging.getLogger(__name__)


_ARGUMENT_ENCODER = json.JSONEncoder(ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def model_request(ctx, request, wait):
    tool_calls = {}
    tool_event_ids = []
    for message in request.messages:
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                call_id = call["id"]
                tool_calls[call_id] = ctx.tool_events.get((message.id, call_id))
        elif isinstance(message, ToolMessage):
            event_id = tool_calls.get(message.tool_call_id)
            if event_id is not None:
                tool_event_ids.append(event_id)
    model = request.model
    return ctx.recorder.observe("model_request", data={
        "round": ctx.model_attempts,
        "model": getattr(model, "model_name", None) or type(model).__name__,
        "wait_seconds": wait,
        "tool_event_ids": tool_event_ids,
    })


def _tool_arguments(args, fields, limit):
    if limit == 0:
        return "disabled", ()
    if fields is None or args.keys() - fields.keys():
        return "unsupported", ()
    encoded = bytearray()
    try:
        for part in _ARGUMENT_ENCODER.iterencode(args):
            remaining = limit - len(encoded)
            if len(part) > remaining:
                return "over_limit", ()
            encoded.extend(part.encode("utf-8"))
            if len(encoded) > limit:
                return "over_limit", ()
    except (TypeError, ValueError, RecursionError):
        return "unsupported", ()
    return "retained", (("arguments", 1, "json", bytes(encoded)),)


def _failure_state(exc):
    return "cancelled" if isinstance(exc, CancelledError) else "failed"


def retrieval_observer(recorder, tool):
    """Map already-materialized stage results without querying an index."""
    parent = tool

    def project(stage, state, data, hits):
        nonlocal parent
        rows = []
        refs = []
        for rank, hit in enumerate(hits, 1):
            chunk, scores, passage = hit
            metadata = chunk.metadata
            rows.append(dict(document_id=chunk.source_ref, chunk_id=chunk.id,
                             source_path=metadata["source_path"], source_sha256=metadata["source_sha256"],
                             location=metadata["body_span"], scores=scores))
            refs.append(payload("chunk_body", chunk.text, rank, text=True))
            if passage is not None:
                refs.append(payload("passage", passage, rank, text=True))
        content = data.get("content")
        if content is not None:
            refs.append(payload("stage_output", content))
        event = recorder.observe(stage, parent=parent, state=state, rows=tuple(rows),
                                data={k: v for k, v in data.items() if k != "content"},
                                payloads=tuple(refs))
        if stage == "search_start":
            parent = event or tool

    def observe(stage, state, data, hits):
        try:
            project(stage, state, data, hits)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            recorder.missing.append((stage, type(exc).__name__))
            LOGGER.warning("trace_stage_projection_failed task_id=%s stage=%s error_type=%s",
                           recorder.id, stage, type(exc).__name__)

    return observe


async def observed_tool(request, handler, validate_tool):
    ctx = request.runtime.context
    ctx.tool_attempts += 1
    fields = request.tool.tool_call_schema.model_fields if request.tool is not None else None
    if not ctx.recorder or not ctx.recorder.accepted:
        return await validate_tool(request, handler, fields)
    call = request.tool_call
    started = time.monotonic()
    arguments_status, refs = _tool_arguments(call["args"], fields, ctx.recorder.writer.settings.max_tool_argument_bytes)
    messages = request.state.get("messages", ())
    source = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
    key = (getattr(source, "id", None), call["id"])
    event = ctx.recorder.observe("tool_request", parent=ctx.model_events.get(key) or "root",
                                 data={"name": call["name"], "tool_call_id": call["id"],
                                       "call": ctx.tool_attempts, "arguments_status": arguments_status},
                                 payloads=refs)
    ctx.tool_events[key] = event
    token = stage_observer.set(retrieval_observer(ctx.recorder, event) if event else None)
    try:
        reply = await validate_tool(request, handler, fields)
    except BaseException as exc:
        if event:
            ctx.recorder.observe("tool_result", parent=event, state=_failure_state(exc),
                                 data={"error_type": type(exc).__name__,
                                       "elapsed_seconds": time.monotonic() - started})
        raise
    finally:
        stage_observer.reset(token)
    if event:
        ctx.recorder.observe("tool_result", parent=event,
                             state="failed" if isinstance(reply, ToolMessage) and reply.status == "error" else "ok",
                             data={"elapsed_seconds": time.monotonic() - started})
    return reply
