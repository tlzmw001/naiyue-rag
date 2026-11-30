"""Interpret the model's document selection independently of transport."""

import json
from pathlib import PurePosixPath

from markdown_it import MarkdownIt


class InvalidToolResponse(RuntimeError):
    code = "agent_invalid_tool_response"


def validate_answer_protocol(answer: str) -> None:
    blocks = answer.split("</tool_call>")
    if (len(blocks) > 1 and not blocks[-1].strip()
            and all(block.lstrip().startswith("<tool_call>") for block in blocks[:-1])):
        raise InvalidToolResponse(InvalidToolResponse.code)


def remember_titles(titles, name, result):
    if name == "search_knowledge":
        documents = result.get("evidence", ())
    elif name == "read_document":
        documents = (result,)
    elif name == "related_documents":
        documents = (result, *result.get("items", ()))
    else:
        documents = result.get("items", ())
    for document in documents:
        if not isinstance(document, dict) or not isinstance(path := document.get("source_path"), str):
            continue
        title = document.get("title")
        if not title and path not in titles and name == "search_knowledge":
            heading = next((part["text"] for part in document.get("contexts", ())
                            if part["context_kind"] == "document_title"), "")
            if heading:
                tokens = MarkdownIt("commonmark").parse(heading.lstrip("\ufeff"))
                if len(tokens) == 3 and tokens[0].type == "heading_open":
                    title = tokens[1].content
        if title or path not in titles:
            titles[path] = title or PurePosixPath(path).stem


def select_sources(text, titles):
    answer, _, last_line = text.rstrip().rpartition("\n")
    if not last_line.startswith("SOURCES:"):
        return text, [], "missing"
    try:
        paths = json.loads(last_line.removeprefix("SOURCES:"))
    except (ValueError, RecursionError):
        return answer.rstrip(), [], "invalid"
    if not isinstance(paths, list) or any(not isinstance(path, str) for path in paths):
        return answer.rstrip(), [], "invalid"
    selected = [{"title": titles[path], "source_path": path} for path in dict.fromkeys(paths) if path in titles]
    status = "unknown_path" if any(path not in titles for path in paths) else "ok"
    return answer.rstrip(), selected, status


def finalize_answer(text, titles, max_answer_bytes):
    answer, selected, status = select_sources(text, titles)
    if len(answer.encode()) > max_answer_bytes:
        raise RuntimeError("agent_answer_limit")
    if not answer.strip():
        raise RuntimeError("agent_empty_answer")
    validate_answer_protocol(answer)
    return dict(answer=answer, selected_sources=selected, source_selection_status=status)
