"""Read operations consumed by a knowledge task, independent of storage and transport."""

import math
from typing import Protocol


class KnowledgeAccess(Protocol):
    async def snapshot(
        self,
        *,
        expected_revision=None,
        timeout_seconds=None,
        scope_document_ids=None,
        exclude_document_ids=None,
    ) -> dict: ...

    async def search_knowledge(self, query: str, *, expected_revision: int, **options) -> dict: ...

    async def find_documents(self, term: str = "", *, expected_revision: int, **options) -> dict: ...

    async def read_document(
        self,
        document_id: str,
        *,
        expected_revision: int,
        mode=None,
        offset=None,
        limit=None,
        start_line=None,
        end_line=None,
        **options,
    ) -> dict: ...

    async def related_documents(
        self, document_id: str, *, expected_revision: int, direction="both", relation_type=None, **options
    ) -> dict: ...


def tool_sources(name, result, call_id):
    fields = ("document_id", "source_path", "source_sha256")
    if name == "search_knowledge":
        documents = result.get("evidence", ())
        fields += ("body_span", "chunk_id")
    elif name == "read_document":
        documents = (result,)
        if result.get("span"):
            fields += ("span",)
    elif name == "related_documents":
        documents = (result, *result.get("items", ()))
    else:
        documents = result.get("items", ())
    return [
        dict(call_id=call_id, **{field: document[field] for field in fields})
        for document in documents if isinstance(document, dict) and all(field in document for field in fields)
    ]


def validate_submission_input(question, attachment, timeout_seconds, *, max_input, default_timeout):
    if not isinstance(question, str) or not question.strip() or not isinstance(attachment, str):
        raise ValueError("agent_invalid_request")
    if len(question.encode()) + len(attachment.encode()) > max_input:
        raise ValueError("agent_input_limit")
    seconds = default_timeout if timeout_seconds is None else timeout_seconds
    if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("agent_invalid_deadline")
    return seconds
