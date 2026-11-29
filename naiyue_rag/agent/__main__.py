"""Run a single knowledge task against an existing index and selected chat model."""

import argparse
import logging
import asyncio
import json
from pathlib import Path

from naiyue_rag import load_application_settings

from .model import open_agent_model
from .host import open_knowledge_agent

LOGGER = logging.getLogger(__name__)


async def investigate(args, *, emit=None):
    settings = load_application_settings(args.config)
    attachment = ""
    if args.attachment:
        with args.attachment.open("rb") as stream:
            payload = stream.read(settings.agent.max_input_bytes + 1)
        if len(payload) > settings.agent.max_input_bytes:
            raise ValueError("agent_input_limit")
        attachment = payload.decode("utf-8")
    async with open_knowledge_agent(settings, args.model, capture_candidates=args.candidate_trace,
                                    model_opener=open_agent_model) as (agent, archive_status):
        result = await agent.investigate(
            args.question, attachment=attachment,
            expected_revision=args.revision, timeout_seconds=args.timeout,
        )
        if "archive_status" not in result:
            result["archive_status"] = archive_status
            if archive_status == "unavailable":
                LOGGER.error("trace_unavailable task_id=%s", result["task_id"])
        if emit is not None:
            emit(result)
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", required=True, type=Path, help="Existing RAG config with a published index"
    )
    parser.add_argument("--model", required=True, help="Explicit chat model ID in the model registry")
    parser.add_argument("--attachment", type=Path, help="UTF-8 task attachment approved for this model")
    parser.add_argument(
        "--candidate-trace",
        action="store_true",
        help="Include ordered retrieval stage IDs for offline evaluation",
    )
    parser.add_argument("--revision", type=int)
    parser.add_argument("--timeout", type=float)
    parser.add_argument("question")
    def emit(result):
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)

    asyncio.run(investigate(parser.parse_args(), emit=emit))


if __name__ == "__main__":
    main()
