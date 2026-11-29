"""Own the chat transport separately from retrieval and scoring clients."""

from contextlib import asynccontextmanager

import httpx
from langchain_openai import ChatOpenAI


@asynccontextmanager
async def open_agent_model(registry, model_id, *, environ=None, transport=None):
    settings = registry.llm_settings(model_id)
    key = registry.resolve_key(model_id, environ=environ)
    # The service uses the async client. Own both SDK transports for clean shutdown.
    with httpx.Client(timeout=settings.timeout_seconds, trust_env=False) as sync_client:
        async with httpx.AsyncClient(
            timeout=settings.timeout_seconds, trust_env=False, transport=transport
        ) as client:
            yield ChatOpenAI(
                model=settings.model,
                base_url=settings.base_url,
                api_key=key,
                timeout=settings.timeout_seconds,
                max_retries=0,
                temperature=settings.temperature,
                max_tokens=settings.max_output_tokens,
                extra_body=settings.extra_body,
                http_async_client=client,
                http_client=sync_client,
                use_responses_api=False,
            )
