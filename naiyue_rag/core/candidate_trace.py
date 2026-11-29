"""Opt-in ordered stage observations from a single completed retrieval."""

from contextvars import ContextVar

candidate_sink = ContextVar("candidate_sink", default=None)


def record_candidates(hybrid, ranked, result):
    target = candidate_sink.get()
    if target is None:
        return
    sources = {}
    for hits in (hybrid.dense_hits, hybrid.sparse_hits):
        for hit in hits:
            chunk = hit.chunk
            if chunk.id not in sources:
                sources[chunk.id] = dict(
                    document_id=chunk.source_ref,
                    source_path=chunk.metadata["source_path"],
                    source_sha256=chunk.metadata["source_sha256"],
                    span=dict(chunk.metadata["body_span"]),
                )
    target.update(
        trace_id=hybrid.trace_report["trace_id"],
        dense=[h.chunk.id for h in hybrid.dense_hits],
        sparse=[h.chunk.id for h in hybrid.sparse_hits],
        fusion=[h.chunk.id for h in hybrid.hits],
        rerank=[h["chunk_id"] for h in ranked.hits] if ranked.settings.enabled else None,
        final=[e["chunk_id"] for e in result["evidence"]],
        omitted=result["omitted"],
        sources=sources,
        retrieval_configuration=hybrid.settings.to_dict(),
        rerank_configuration=ranked.settings.to_dict(),
    )


# Independent of the legacy response sidecar. Entry points capture this context
# before submitting to the existing retrieval scheduler.
stage_observer = ContextVar("stage_observer", default=None)


def observe_stage(stage, *, state="ok", data=None, hits=()):
    target = stage_observer.get()
    if target is not None:
        target(stage, state, data or {}, hits)
