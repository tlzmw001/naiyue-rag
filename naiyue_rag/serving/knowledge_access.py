"""Asynchronous, version-bound access to an existing shared retrieval service."""

import asyncio
from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import math
import time
from pathlib import PurePosixPath

from ..core.errors import QueryJobError, StorageError
from ..ingestion.markdown_structure import source_span
from ..storage.document_views import _valid_document_id
from ..storage.query_cache import current_query_cache
from ..core.candidate_trace import candidate_sink, observe_stage, stage_observer
from .control import RetrievalError, checkpoint


def _invalid():
    raise QueryJobError("request", "query_invalid_request")


@dataclass(frozen=True)
class DocumentRead:
    operation: str
    document_id: str | None
    revision: int | None
    scope: tuple | None
    excluded: tuple
    term: str
    direction: str
    relation_type: str | None
    start: int | None
    end: int | None
    page_size: int
    cursor: str | None

    def page(self, items, header, max_bytes):
        identity = (
            self.operation,
            self.document_id,
            header,
            self.scope,
            self.excluded,
            self.term,
            self.direction,
            self.relation_type,
        )
        prefix = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
        offset = 0
        if self.cursor is not None:
            if not isinstance(self.cursor, str) or len(self.cursor) > 96:
                _invalid()
            key, _, number = self.cursor.partition(":")
            if key != prefix or not number.isascii() or not number.isdigit():
                _invalid()
            offset = int(number)
            if offset >= len(items):
                _invalid()
        end = min(offset + self.page_size, len(items))
        while end >= offset:
            checkpoint()
            page = header | dict(
                items=items[offset:end], next_cursor=(f"{prefix}:{end}" if end < len(items) else None)
            )
            if len(json.dumps(page, ensure_ascii=False).encode()) <= max_bytes:
                if end > offset or not items:
                    return deepcopy(page)
                break
            end = offset + (end - offset) // 2 if end > offset else offset - 1
        raise StorageError("document_limit_exceeded")


def _document_metadata(bundle_id, chunks):
    def collect():
        metadata = {}
        for chunk in chunks:
            metadata.setdefault(chunk.source_ref, chunk.metadata)
        return metadata

    cache = current_query_cache()
    if cache is None:
        return collect()
    key = ("knowledge_document_metadata", bundle_id)
    with cache.lock:
        if key not in cache.values:
            cache.values[key] = collect()
        return cache.values[key]


def _document_title(metadata, document_id, source_path):
    info = metadata.get(document_id, {}).get("document_info", {})
    return info.get("title", {}).get("value") or PurePosixPath(source_path).stem


def read_snapshot(manager, settings, request):
    active, bundle = manager._document_bundle(request.revision)
    revision = active.revision if active else 0
    header = dict(revision=revision, bundle_id=active.version.bundle_id if active else None)
    if request.operation == "snapshot" and request.scope is None and not request.excluded:
        return header
    documents = {doc.id: doc for doc in bundle.documents} if bundle else {}
    visible = set(documents) if request.scope is None else set(request.scope)
    if not visible <= documents.keys() or not set(request.excluded) <= documents.keys():
        raise QueryJobError("resources", "query_invalid_scope", active=active)
    if request.operation == "snapshot":
        return header
    visible.difference_update(request.excluded)
    if request.document_id is not None and request.document_id not in visible:
        raise QueryJobError("resources", "query_invalid_scope", active=active)

    doc_id = request.document_id
    chunks = bundle.chunks if bundle else ()
    max_bytes = settings.evidence.max_response_bytes
    metadata = _document_metadata(header["bundle_id"], chunks)
    if request.operation == "find":
        items = []
        for uid in sorted(visible):
            doc = documents[uid]
            path = doc.metadata["source_path"]
            meta = metadata.get(uid, {})
            info = meta.get("document_info", {})
            title = _document_title(metadata, uid, path)
            if request.term.casefold() in (title + " " + path).casefold() or uid == request.term:
                items.append(
                    dict(
                        document_id=uid,
                        title=title,
                        role=meta.get("document_classification"),
                        declared_level=info.get("declared_level"),
                        directory_level=info.get("directory_level"),
                        source_path=path,
                        source_sha256=doc.metadata["source_sha256"],
                    )
                )
        return request.page(items, header, max_bytes)
    doc = documents[doc_id]
    starts = doc.metadata["line_starts"]
    header.update(
        document_id=doc_id,
        source_path=doc.metadata["source_path"],
        source_sha256=doc.metadata["source_sha256"],
        line_count=len(starts),
        title=_document_title(metadata, doc_id, doc.metadata["source_path"]),
    )
    if request.operation == "related":
        items = []
        for edge in bundle.relations["edges"]:
            origin, target = edge["from_document_id"], edge["to_document_id"]
            if doc_id not in (origin, target) or origin not in visible or target not in visible:
                continue
            outgoing = origin == doc_id
            direction = "out" if outgoing else "in"
            if request.direction not in ("both", direction):
                continue
            if request.relation_type is not None and request.relation_type != edge["kind"]:
                continue
            neighbor = documents[target if outgoing else origin]
            items.append(dict(edge, direction=direction, neighbor_path=neighbor.metadata["source_path"],
                              document_id=neighbor.id, source_path=neighbor.metadata["source_path"],
                              source_sha256=neighbor.metadata["source_sha256"]))
        for item in items:
            item["title"] = _document_title(metadata, item["document_id"], item["source_path"])
        return request.page(sorted(items, key=lambda e: e["edge_id"]), header, max_bytes)
    if request.start is None:
        headings = {}
        for chunk in chunks:
            if chunk.source_ref == doc_id:
                for ctx in chunk.metadata["contexts"]:
                    if ctx["context_kind"] in ("document_title", "section_heading", "dimension"):
                        headings[ctx["span"]["line_start"]] = ctx["text"]
        items = [dict(line=line, heading=text) for line, text in sorted(headings.items())]
        return request.page(items, header, max_bytes)
    end_line = request.end
    if request.operation == "body_page":
        if request.start > len(starts):
            return header | dict(text="", span=None, next_line=None)
        end_line = min(len(starts), end_line or len(starts))
    if not starts and (request.start, request.end) == (1, 1):
        return header | dict(text="", span=None, next_line=None)
    if end_line > len(starts):
        _invalid()
    start = starts[request.start - 1]
    last = request.start - 1
    stop = start
    while last < end_line:
        checkpoint()
        candidate = starts[last + 1] if last + 1 < len(starts) else len(doc.text)
        if candidate - start > settings.evidence.max_context_characters:
            break
        last += 1
        stop = candidate
    if last < request.start:
        raise StorageError("document_limit_exceeded")
    while last >= request.start:
        page = header | dict(
            text=doc.text[start:stop],
            span=source_span(doc, start, stop),
            next_line=last + 1 if last < len(starts) else None,
        )
        if len(json.dumps(page, ensure_ascii=False).encode()) <= max_bytes:
            return page
        checkpoint()
        last = (request.start + last) // 2 if last > request.start else last - 1
        stop = starts[last] if last < len(starts) else len(doc.text)
    raise StorageError("document_limit_exceeded")


class LocalKnowledgeAccess:
    def __init__(self, service, *, capture_candidates=False):
        self._capture_candidates = capture_candidates
        self.service = service
        self.waiting_for_permit = 0
        self._permits = asyncio.Semaphore(service.settings.retrieval.max_concurrent_queries)

    async def _execute(self, submit, *args, timeout_seconds=None, observe_timing=False, **kwargs):
        seconds = (
            self.service.settings.retrieval.request_timeout_seconds
            if timeout_seconds is None
            else timeout_seconds
        )
        if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds <= 0:
            raise RetrievalError("retrieval_invalid_request")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + seconds
        timing = observe_timing and stage_observer.get() is not None
        started = time.monotonic() if timing else None
        waited = None
        handle = None
        try:
            async with asyncio.timeout_at(deadline):
                self.waiting_for_permit += 1
                try:
                    await self._permits.acquire()
                finally:
                    self.waiting_for_permit -= 1
                try:
                    if timing:
                        waited = time.monotonic() - started
                    remaining = deadline - loop.time()
                    if remaining <= 0:
                        raise RetrievalError("retrieval_timeout")
                    handle = submit(*args, timeout_seconds=remaining, **kwargs)
                    return await handle.async_result()
                finally:
                    self._permits.release()
        except TimeoutError:
            raise RetrievalError("retrieval_timeout") from None
        finally:
            if timing:
                metrics = {"permit_wait_seconds": waited if waited is not None else time.monotonic() - started}
                if handle is not None:
                    status = handle.status()
                    metrics.update(queue_seconds=status["queue_seconds"], execution_seconds=status["execution_seconds"],
                                   scheduler_state=status["state"])
                observe_stage("retrieval_timing", data=metrics)

    async def snapshot(
        self,
        *,
        expected_revision=None,
        timeout_seconds=None,
        scope_document_ids=None,
        exclude_document_ids=None,
    ):
        return await self._read(
            "snapshot",
            None,
            expected_revision,
            timeout_seconds=timeout_seconds,
            scope_document_ids=scope_document_ids,
            exclude_document_ids=exclude_document_ids,
        )

    async def search_knowledge(self, query, *, expected_revision, **options):
        if type(expected_revision) is not int or expected_revision < 0:
            _invalid()
        trace = {} if self._capture_candidates else None
        token = candidate_sink.set(trace)
        try:
            result = await self._execute(
                self.service.submit, query, expected_revision=expected_revision, observe_timing=True, **options
            )
        finally:
            candidate_sink.reset(token)
        return result if trace is None else result | dict(candidate_trace=trace)

    async def find_documents(self, term="", *, expected_revision, **options):
        if not isinstance(term, str):
            _invalid()
        return await self._read("find", None, expected_revision, term=term, **options)

    async def read_document(
        self,
        document_id,
        *,
        expected_revision,
        start_line=None,
        end_line=None,
        mode=None,
        offset=None,
        limit=None,
        **options,
    ):
        if not _valid_document_id(document_id):
            _invalid()
        if mode not in (None, "body", "outline"):
            _invalid()
        has_range = start_line is not None or end_line is not None
        has_page = offset is not None or limit is not None
        if (mode == "outline" and (has_range or has_page)) or (has_range and has_page):
            _invalid()
        if mode == "body" or has_page:
            if options.get("cursor") is not None:
                _invalid()
            if not has_range:
                if any(v is not None and (type(v) is not int or v < 1) for v in (offset, limit)):
                    _invalid()
                first = offset or 1
                return await self._read(
                    "body_page",
                    document_id,
                    expected_revision,
                    start=first,
                    end=None if limit is None else first + limit - 1,
                    **options,
                )
        if (start_line, end_line) != (None, None):
            if type(start_line) is not int or type(end_line) is not int or not 1 <= start_line <= end_line:
                _invalid()
            if options.get("cursor") is not None:
                _invalid()
        return await self._read(
            "read", document_id, expected_revision, start=start_line, end=end_line, **options
        )

    async def related_documents(
        self, document_id, *, expected_revision, direction="both", relation_type=None, **options
    ):
        if (
            not _valid_document_id(document_id)
            or direction not in ("both", "in", "out")
            or relation_type not in (None, "markdown_link", "filename_pair")
        ):
            _invalid()
        return await self._read(
            "related",
            document_id,
            expected_revision,
            direction=direction,
            relation_type=relation_type,
            **options,
        )

    async def _read(
        self,
        operation,
        doc,
        revision,
        *,
        scope_document_ids=None,
        exclude_document_ids=None,
        timeout_seconds=None,
        cursor=None,
        term="",
        direction="both",
        relation_type=None,
        start=None,
        end=None,
        page_size=20,
    ):
        if type(page_size) is not int or not 1 <= page_size <= self.service.settings.storage.max_chunks:
            _invalid()
        if operation != "snapshot" and (type(revision) is not int or revision < 0):
            _invalid()
        processor = self.service._processor
        scope = processor._ids(scope_document_ids, optional=True)
        excluded = processor._ids(exclude_document_ids)
        request = DocumentRead(
            operation,
            doc,
            revision,
            scope,
            excluded,
            term,
            direction,
            relation_type,
            start,
            end,
            page_size,
            cursor,
        )
        return await self._execute(self.service._scheduler.submit, request, timeout_seconds=timeout_seconds)
