"""Tests for Dual-LLM router: Pydantic JSON validation, retries, and mocked Groq/Gemini calls."""

from __future__ import annotations

import json

import httpx

from backend.core.config import Settings
from backend.schemas.api_schemas import MemoryExtraction
from backend.services.llm_router import LLMRouterService, retry_with_backoff


def test_memory_extraction_schema_normalizes_and_deduplicates() -> None:
    ext = MemoryExtraction.model_validate(
        {
            "people_tags": ["Dadi", " dadi ", "Papa", ""],
            "place": "Jaipur",
            "approx_year": 1998,
            "occasion": "festival",
            "clean_transcript": "Diwali night on the rooftop.",
        }
    )
    assert ext.occasion == "Festival"
    assert ext.people_tags == ["Dadi", "Papa"]
    assert ext.approx_year == 1998


async def test_retry_with_backoff_recovers_from_429() -> None:
    attempts = 0
    sleeps: list[float] = []

    async def fake_sleep(delay: float) -> None:
        sleeps.append(delay)

    async def flaky_op() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            req = httpx.Request("POST", "https://api.groq.com/test")
            resp = httpx.Response(429, request=req)
            raise httpx.HTTPStatusError("rate limited", request=req, response=resp)
        return "ok"

    result = await retry_with_backoff(flaky_op, max_retries=3, base_delay_s=0.1, sleep_fn=fake_sleep)
    assert result == "ok"
    assert attempts == 3
    assert len(sleeps) == 2
    assert sleeps[1] > sleeps[0]


async def test_groq_metadata_extraction_mocked_http() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "people_tags": ["Dadi", "Meera"],
                                    "place": "Jaipur",
                                    "approx_year": 1998,
                                    "occasion": "Festival",
                                    "clean_transcript": "Diwali terrace in Jaipur with Dadi and Meera.",
                                }
                            )
                        }
                    }
                ],
                "usage": {"total_tokens": 92},
            },
        )

    settings = Settings(groq_api_key="test-groq-key")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        router = LLMRouterService(settings, http_client=client)
        extraction, meta = await router.extract_memory_metadata(
            "diwali terrace jaipur 1998 dadi meera"
        )

    assert extraction.occasion == "Festival"
    assert extraction.place == "Jaipur"
    assert extraction.approx_year == 1998
    assert meta.model_used == settings.groq_chat_model
    assert meta.tokens_used == 92


async def test_fallback_extraction_without_api_keys() -> None:
    settings = Settings(groq_api_key=None, gemini_api_key=None)
    router = LLMRouterService(settings)
    extraction, meta = await router.extract_memory_metadata(
        "Our winter train trip to Shimla in 2001 with Papa and Ananya"
    )
    assert extraction.occasion == "Travel"
    assert extraction.place == "Shimla"
    assert extraction.approx_year == 2001
    assert "Papa" in extraction.people_tags
    assert meta.model_used == "fallback-extract"
