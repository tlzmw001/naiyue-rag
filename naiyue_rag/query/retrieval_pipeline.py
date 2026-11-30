"""An explicit complete retrieval flow; each layer retains its own failure contract."""
from ..serving.control import checkpoint
from ..storage.query_cache import query_version_scope
from ..core.candidate_trace import record_candidates, observe_stage, stage_observer


class RetrievalPipeline:
    def __init__(self,search,reranker,builder):
        self.search=search;self.reranker=reranker;self.builder=builder

    def query(self,query,*,scope_document_ids=None,exclude_document_ids=None,expected_revision=None):
        with query_version_scope():
            return self._query(query, scope_document_ids, exclude_document_ids, expected_revision)

    def _query(self, query, scope_document_ids, exclude_document_ids, expected_revision):
        observe_stage("search_start", data=dict(expected_revision=expected_revision,
            content=dict(query=query, scope=scope_document_ids, excluded=exclude_document_ids)))
        stage = "query"
        try:
            checkpoint()
            hybrid=self.search.search(query,scope_document_ids=scope_document_ids,
                exclude_document_ids=exclude_document_ids,expected_revision=expected_revision)
            stage = "rerank"
            checkpoint();ranked=self.reranker.rerank(hybrid)
            stage = "packing"
            checkpoint();result=self.builder.build(ranked)
            checkpoint()
            if stage_observer.get() is not None:
                chunks = {hit.chunk.id: hit.chunk for hit in hybrid.hits}
                observe_stage("final", state="ok" if result["evidence"] else "empty",
                    data=dict(content={key: result[key] for key in ("status", "evidence", "omitted")},
                              omitted=result["omitted"],
                              retrieval_trace_id=hybrid.trace_report["trace_id"]),
                    hits=tuple((chunks[e["chunk_id"]], e["retrieval"], None)
                               for e in result["evidence"]))
            record_candidates(hybrid,ranked,result)
            return result
        except Exception as error:
            code = getattr(error, "code", type(error).__name__)
            observe_stage(stage + "_end", state="cancelled" if code == "retrieval_cancelled" else "failed",
                          data=dict(error=code))
            raise
