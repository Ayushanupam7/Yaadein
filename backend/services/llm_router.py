"""Dual-LLM routing service: Groq (low-latency) & Gemini (multimodal + storytelling).

Includes:
- Exponential backoff retries on HTTP 429 / 5xx errors
- Strict Pydantic JSON validation for extraction & search intent parsing
- Structured JSON logging of model_used, latency_ms, and tokens_used
- Graceful local deterministic fallbacks when API keys are unset (demo mode)
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TypeVar

import httpx

from backend.core.config import Settings
from backend.core.logging_utils import log_event
from backend.schemas.api_schemas import (
    VALID_OCCASIONS,
    MemoryExtraction,
    SearchIntent,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

_YEAR_RE = re.compile(r"\b(19[2-9]\d|20[0-3]\d)\b")
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


@dataclass(frozen=True)
class LLMCallResult:
    text: str
    model_used: str
    latency_ms: float
    tokens_used: int = 0


def _extract_json_block(raw: str) -> dict:
    """Extract a JSON object from raw LLM output, tolerating fenced markdown blocks."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Model response did not contain a valid JSON object.")
    return json.loads(cleaned[start : end + 1])


def _is_retryable_exception(exc: Exception) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in _RETRYABLE_STATUS_CODES
    if isinstance(exc, (httpx.TimeoutException, httpx.ConnectError)):
        return True
    status_code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if isinstance(status_code, int) and status_code in _RETRYABLE_STATUS_CODES:
        return True
    msg = str(exc).lower()
    return any(tok in msg for tok in ("429", "rate limit", "resource_exhausted", "503", "500"))


async def retry_with_backoff(
    operation: Callable[[], Awaitable[T]],
    *,
    max_retries: int = 3,
    base_delay_s: float = 0.4,
    sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    """Retry async LLM calls with exponential backoff on 429 and 5xx errors."""
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            return await operation()
        except Exception as exc:
            last_exc = exc
            if attempt >= max_retries or not _is_retryable_exception(exc):
                raise
            delay = base_delay_s * (2**attempt)
            logger.warning(
                "Retryable LLM error on attempt %d/%d (%s); sleeping %.2fs",
                attempt + 1,
                max_retries,
                exc,
                delay,
            )
            await sleep_fn(delay)
    raise last_exc or RuntimeError("retry_with_backoff exited unexpectedly.")


def _heuristic_extract_memory(text: str) -> MemoryExtraction:
    """Deterministic fallback extractor used in demo mode or when Groq is unavailable."""
    cleaned = " ".join((text or "").strip().split())
    lower = cleaned.lower()

    year_match = _YEAR_RE.search(cleaned)
    approx_year = int(year_match.group(1)) if year_match else None

    occasion = "Everyday"
    keyword_map = {
        "Festival": ("diwali", "holi", "eid", "puja", "navratri", "christmas", "pongal", "diya"),
        "Travel": ("trip", "travel", "shimla", "goa", "jaipur", "kerala", "darjeeling", "train", "beach", "mountain"),
        "Childhood": ("childhood", "school", "bicycle", "cycle", "cricket", "kid", "toddler", "baby"),
        "Milestone": ("wedding", "marriage", "birthday", "graduation", "anniversary", "house", "convocation"),
        "Portrait": ("portrait", "studio", "headshot", "framed", "black and white"),
    }
    for occ, terms in keyword_map.items():
        if any(term in lower for term in terms):
            occasion = occ
            break

    # Extract recognizable places from simple patterns
    known_places = [
        "Jaipur",
        "Shimla",
        "Goa",
        "Delhi",
        "Mumbai",
        "Kolkata",
        "Chennai",
        "Varanasi",
        "Kerala",
        "Darjeeling",
        "Pune",
        "Bengaluru",
        "Bangalore",
        "Lucknow",
        "Amritsar",
        "Udaipur",
        "Manali",
        "Rishikesh",
    ]
    place: str | None = None
    for candidate in known_places:
        if candidate.lower() in lower:
            place = candidate
            break
    if not place:
        m = re.search(r"\b(?:in|at|to)\s+([A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]{2,})?)", cleaned)
        if m and m.group(1).lower() not in {"the", "our", "my", "diwali", "holi", "summer", "winter"}:
            place = m.group(1)

    # Extract family terms & capitalized names
    family_terms = [
        "Dadi",
        "Dada",
        "Nani",
        "Nana",
        "Papa",
        "Maa",
        "Mom",
        "Dad",
        "Aarav",
        "Ananya",
        "Meera",
        "Rohan",
        "Kabir",
        "Priya",
        "Vikram",
        "Bua",
        "Chacha",
        "Masi",
    ]
    people = [term for term in family_terms if re.search(rf"\b{re.escape(term)}\b", cleaned, re.IGNORECASE)]

    return MemoryExtraction(
        people_tags=people,
        place=place,
        approx_year=approx_year,
        occasion=occasion if occasion in VALID_OCCASIONS else "Everyday",  # type: ignore[arg-type]
        clean_transcript=cleaned,
    )


def _heuristic_parse_intent(query: str) -> SearchIntent:
    """Deterministic fallback parser for search intent & SQL metadata filters."""
    cleaned = " ".join((query or "").strip().split())
    lower = cleaned.lower()

    year_match = _YEAR_RE.search(cleaned)
    approx_year = int(year_match.group(1)) if year_match else None

    occasion = None
    for occ, terms in {
        "Festival": ("festival", "diwali", "holi", "eid", "puja", "navratri", "christmas"),
        "Travel": ("travel", "trip", "vacation", "holiday", "shimla", "goa", "train", "beach"),
        "Childhood": ("childhood", "kid", "school", "bicycle", "cricket"),
        "Milestone": ("wedding", "birthday", "graduation", "milestone", "anniversary"),
        "Portrait": ("portrait", "studio", "headshot"),
        "Everyday": ("everyday", "sunday", "chai", "dinner", "kitchen"),
    }.items():
        if any(term in lower for term in terms):
            occasion = occ
            break

    place = None
    for candidate in (
        "Jaipur",
        "Shimla",
        "Goa",
        "Delhi",
        "Mumbai",
        "Kolkata",
        "Varanasi",
        "Kerala",
        "Darjeeling",
        "Lucknow",
        "Amritsar",
        "Udaipur",
        "Manali",
    ):
        if candidate.lower() in lower:
            place = candidate
            break

    return SearchIntent(
        semantic_query=cleaned or query,
        occasion=occasion,  # type: ignore[arg-type]
        approx_year=approx_year,
        place=place,
    )


class LLMRouterService:
    """Routes low-latency tasks to Groq and multimodal/storytelling tasks to Gemini."""

    GROQ_BASE_URL = "https://api.groq.com/openai/v1"

    def __init__(
        self,
        settings: Settings,
        *,
        http_client: httpx.AsyncClient | None = None,
        sleep_fn: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.settings = settings
        self._http_client = http_client
        self._sleep_fn = sleep_fn

    def _log_call(
        self,
        *,
        provider: str,
        model_used: str,
        task: str,
        latency_ms: float,
        tokens_used: int = 0,
        status: str = "ok",
    ) -> None:
        log_event(
            logger,
            "llm_call",
            provider=provider,
            model_used=model_used,
            task=task,
            latency_ms=round(latency_ms, 2),
            tokens_used=tokens_used,
            status=status,
        )

    async def transcribe_audio(
        self,
        audio_bytes: bytes | None,
        filename: str = "voice_note.webm",
    ) -> LLMCallResult:
        """Transcribe uploaded voice note via Groq Whisper, falling back to Gemini if Groq is unset."""
        t0 = time.perf_counter()
        if not audio_bytes:
            return LLMCallResult(text="", model_used="none", latency_ms=0.0, tokens_used=0)

        ext = filename.lower().rsplit(".", 1)[-1] if "." in filename else "webm"
        mime_map = {
            "webm": "audio/webm",
            "wav": "audio/wav",
            "mp3": "audio/mp3",
            "m4a": "audio/mp4",
            "ogg": "audio/ogg",
        }
        audio_mime = mime_map.get(ext, "audio/webm")

        if self.settings.groq_api_key:
            async def _call_groq() -> dict:
                url = f"{self.GROQ_BASE_URL}/audio/transcriptions"
                headers = {"Authorization": f"Bearer {self.settings.groq_api_key}"}
                files = {"file": (filename, audio_bytes, audio_mime)}
                data = {"model": self.settings.groq_whisper_model, "response_format": "json"}
                if self._http_client is not None:
                    resp = await self._http_client.post(url, headers=headers, files=files, data=data)
                    resp.raise_for_status()
                    return resp.json()
                async with httpx.AsyncClient(timeout=45.0) as client:
                    resp = await client.post(url, headers=headers, files=files, data=data)
                    resp.raise_for_status()
                    return resp.json()

            try:
                payload = await retry_with_backoff(_call_groq, sleep_fn=self._sleep_fn)
                text = str(payload.get("text") or "").strip()
                latency = (time.perf_counter() - t0) * 1000
                self._log_call(
                    provider="groq",
                    model_used=self.settings.groq_whisper_model,
                    task="transcribe",
                    latency_ms=latency,
                )
                return LLMCallResult(
                    text=text,
                    model_used=self.settings.groq_whisper_model,
                    latency_ms=latency,
                    tokens_used=max(1, len(text.split())),
                )
            except Exception as exc:
                logger.warning("Groq transcription failed (%s); trying fallback.", exc)

        if self.settings.gemini_api_key:
            async def _call_gemini() -> tuple[str, int]:
                from google import genai  # type: ignore[import-not-found]
                from google.genai import types  # type: ignore[import-not-found]

                client = genai.Client(api_key=self.settings.gemini_api_key)
                response = await asyncio.to_thread(
                    client.models.generate_content,
                    model=self.settings.gemini_story_model,
                    contents=[
                        types.Part.from_bytes(data=audio_bytes, mime_type=audio_mime),
                        (
                            "Transcribe this short family voice note verbatim in the language "
                            "spoken (English, Hindi, or Hinglish). Return ONLY the spoken text, "
                            "or an empty string if there is no clear speech."
                        ),
                    ],
                )
                text = (response.text or "").strip()
                usage = getattr(response, "usage_metadata", None)
                tokens = int(getattr(usage, "total_token_count", 0) or 0)
                return text, tokens

            try:
                text, tokens = await retry_with_backoff(_call_gemini, sleep_fn=self._sleep_fn)
                latency = (time.perf_counter() - t0) * 1000
                self._log_call(
                    provider="gemini",
                    model_used=self.settings.gemini_story_model,
                    task="transcribe",
                    latency_ms=latency,
                    tokens_used=tokens,
                )
                return LLMCallResult(
                    text=text,
                    model_used=self.settings.gemini_story_model,
                    latency_ms=latency,
                    tokens_used=tokens,
                )
            except Exception as exc:
                logger.warning("Gemini audio transcription failed (%s); returning empty.", exc)

        latency = (time.perf_counter() - t0) * 1000
        self._log_call(
            provider="fallback",
            model_used="fallback-transcribe",
            task="transcribe",
            latency_ms=latency,
            status="demo_mode",
        )
        return LLMCallResult(
            text="",
            model_used="fallback-transcribe",
            latency_ms=latency,
            tokens_used=0,
        )

    async def extract_memory_metadata(self, raw_text: str) -> tuple[MemoryExtraction, LLMCallResult]:
        """Extract strict Pydantic JSON metadata from transcript/caption using Groq."""
        t0 = time.perf_counter()
        if not raw_text.strip():
            extraction = MemoryExtraction(clean_transcript="")
            return extraction, LLMCallResult(text="{}", model_used="fallback-extract", latency_ms=0.0)

        if not self.settings.groq_api_key:
            if self.settings.gemini_api_key:
                async def _call_gemini_extract() -> tuple[str, int]:
                    from google import genai  # type: ignore[import-not-found]

                    client = genai.Client(api_key=self.settings.gemini_api_key)
                    response = await asyncio.to_thread(
                        client.models.generate_content,
                        model=self.settings.gemini_story_model,
                        contents=(
                            "Extract structured metadata from this short family memory note. "
                            "Return ONLY a JSON object with keys: "
                            "people_tags (array of strings), place (string or null), "
                            "approx_year (integer 1880-2035 or null), "
                            "occasion (Festival|Travel|Childhood|Portrait|Milestone|Everyday), "
                            "clean_transcript (cleaned readable string).\n\n"
                            f"Note: {raw_text}"
                        ),
                    )
                    text = (response.text or "").strip()
                    usage = getattr(response, "usage_metadata", None)
                    tokens = int(getattr(usage, "total_token_count", 0) or 0)
                    return text, tokens

                try:
                    content, tokens = await retry_with_backoff(
                        _call_gemini_extract, sleep_fn=self._sleep_fn
                    )
                    extraction = MemoryExtraction.model_validate(_extract_json_block(content))
                    if not extraction.clean_transcript:
                        extraction.clean_transcript = raw_text.strip()
                    latency = (time.perf_counter() - t0) * 1000
                    self._log_call(
                        provider="gemini",
                        model_used=self.settings.gemini_story_model,
                        task="extract_metadata",
                        latency_ms=latency,
                        tokens_used=tokens,
                    )
                    return extraction, LLMCallResult(
                        text=extraction.model_dump_json(),
                        model_used=self.settings.gemini_story_model,
                        latency_ms=latency,
                        tokens_used=tokens,
                    )
                except Exception as exc:
                    logger.warning("Gemini metadata extraction failed (%s); using heuristic.", exc)

            extraction = _heuristic_extract_memory(raw_text)
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="fallback",
                model_used="fallback-extract",
                task="extract_metadata",
                latency_ms=latency,
                status="demo_mode",
            )
            return extraction, LLMCallResult(
                text=extraction.model_dump_json(),
                model_used="fallback-extract",
                latency_ms=latency,
            )

        system_prompt = (
            "You extract structured metadata from short family memory notes. "
            "Return ONLY a JSON object with keys: "
            "people_tags (array of strings), place (string or null), "
            "approx_year (integer 1880-2035 or null), "
            "occasion (one of: Festival, Travel, Childhood, Portrait, Milestone, Everyday), "
            "clean_transcript (cleaned readable string)."
        )

        async def _call() -> dict:
            url = f"{self.GROQ_BASE_URL}/chat/completions"
            headers = {
                "Authorization": f"Bearer {self.settings.groq_api_key}",
                "Content-Type": "application/json",
            }
            body = {
                "model": self.settings.groq_chat_model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": raw_text},
                ],
            }
            if self._http_client is not None:
                resp = await self._http_client.post(url, headers=headers, json=body)
                resp.raise_for_status()
                return resp.json()
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, headers=headers, json=body)
                resp.raise_for_status()
                return resp.json()

        try:
            payload = await retry_with_backoff(_call, sleep_fn=self._sleep_fn)
            content = str(payload["choices"][0]["message"]["content"])
            tokens = int(payload.get("usage", {}).get("total_tokens", 0))
            parsed_dict = _extract_json_block(content)
            extraction = MemoryExtraction.model_validate(parsed_dict)
            if not extraction.clean_transcript:
                extraction.clean_transcript = raw_text.strip()
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="groq",
                model_used=self.settings.groq_chat_model,
                task="extract_metadata",
                latency_ms=latency,
                tokens_used=tokens,
            )
            return extraction, LLMCallResult(
                text=extraction.model_dump_json(),
                model_used=self.settings.groq_chat_model,
                latency_ms=latency,
                tokens_used=tokens,
            )
        except Exception as exc:
            extraction = _heuristic_extract_memory(raw_text)
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="groq",
                model_used="fallback-extract",
                task="extract_metadata",
                latency_ms=latency,
                status=f"fallback:{type(exc).__name__}",
            )
            logger.warning("Groq metadata extraction failed (%s); using heuristic fallback.", exc)
            return extraction, LLMCallResult(
                text=extraction.model_dump_json(),
                model_used="fallback-extract",
                latency_ms=latency,
            )

    async def parse_search_intent(self, query: str) -> tuple[SearchIntent, LLMCallResult]:
        """Parse user search query into semantic query + optional SQL metadata filters via Groq."""
        t0 = time.perf_counter()
        if not self.settings.groq_api_key:
            intent = _heuristic_parse_intent(query)
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="fallback",
                model_used="fallback-intent",
                task="search_intent",
                latency_ms=latency,
                status="demo_mode",
            )
            return intent, LLMCallResult(
                text=intent.model_dump_json(),
                model_used="fallback-intent",
                latency_ms=latency,
            )

        system_prompt = (
            "Parse a family archive search question into JSON with keys: "
            "semantic_query (string), "
            "occasion (Festival|Travel|Childhood|Portrait|Milestone|Everyday or null), "
            "approx_year (integer or null), place (string or null)."
        )

        async def _call() -> dict:
            url = f"{self.GROQ_BASE_URL}/chat/completions"
            headers = {
                "Authorization": f"Bearer {self.settings.groq_api_key}",
                "Content-Type": "application/json",
            }
            body = {
                "model": self.settings.groq_chat_model,
                "temperature": 0.0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": query},
                ],
            }
            if self._http_client is not None:
                resp = await self._http_client.post(url, headers=headers, json=body)
                resp.raise_for_status()
                return resp.json()
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(url, headers=headers, json=body)
                resp.raise_for_status()
                return resp.json()

        try:
            payload = await retry_with_backoff(_call, sleep_fn=self._sleep_fn)
            content = str(payload["choices"][0]["message"]["content"])
            tokens = int(payload.get("usage", {}).get("total_tokens", 0))
            intent = SearchIntent.model_validate(_extract_json_block(content))
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="groq",
                model_used=self.settings.groq_chat_model,
                task="search_intent",
                latency_ms=latency,
                tokens_used=tokens,
            )
            return intent, LLMCallResult(
                text=intent.model_dump_json(),
                model_used=self.settings.groq_chat_model,
                latency_ms=latency,
                tokens_used=tokens,
            )
        except Exception as exc:
            intent = _heuristic_parse_intent(query)
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="groq",
                model_used="fallback-intent",
                task="search_intent",
                latency_ms=latency,
                status=f"fallback:{type(exc).__name__}",
            )
            logger.warning("Groq intent parsing failed (%s); using heuristic fallback.", exc)
            return intent, LLMCallResult(
                text=intent.model_dump_json(),
                model_used="fallback-intent",
                latency_ms=latency,
            )

    async def describe_photo(
        self,
        image_bytes: bytes,
        *,
        mime_type: str = "image/jpeg",
        context_hint: str = "",
    ) -> LLMCallResult:
        """Generate a warm, grounded visual description of the restored photo via Gemini."""
        t0 = time.perf_counter()
        if not self.settings.gemini_api_key:
            latency = (time.perf_counter() - t0) * 1000
            desc = (
                "Restored vintage family photograph with enhanced clarity, "
                "balanced tones, and preserved warmth."
            )
            self._log_call(
                provider="fallback",
                model_used="fallback-vision",
                task="vision_describe",
                latency_ms=latency,
                status="demo_mode",
            )
            return LLMCallResult(text=desc, model_used="fallback-vision", latency_ms=latency)

        async def _call() -> tuple[str, int]:
            from google import genai  # type: ignore[import-not-found]
            from google.genai import types  # type: ignore[import-not-found]

            client = genai.Client(api_key=self.settings.gemini_api_key)
            prompt = (
                "Describe this restored family photograph concisely in 2 warm, factual sentences. "
                "Focus only on visible people, setting, lighting, clothing, and mood without inventing names."
            )
            if context_hint:
                prompt += f" Optional family context: {context_hint}"

            response = await asyncio.to_thread(
                client.models.generate_content,
                model=self.settings.gemini_vision_model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
                    prompt,
                ],
            )
            text = (response.text or "").strip()
            usage = getattr(response, "usage_metadata", None)
            tokens = int(getattr(usage, "total_token_count", 0) or 0)
            return text, tokens

        try:
            text, tokens = await retry_with_backoff(_call, sleep_fn=self._sleep_fn)
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="gemini",
                model_used=self.settings.gemini_vision_model,
                task="vision_describe",
                latency_ms=latency,
                tokens_used=tokens,
            )
            return LLMCallResult(
                text=text or "Restored family photograph.",
                model_used=self.settings.gemini_vision_model,
                latency_ms=latency,
                tokens_used=tokens,
            )
        except Exception as exc:
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="gemini",
                model_used="fallback-vision",
                task="vision_describe",
                latency_ms=latency,
                status=f"fallback:{type(exc).__name__}",
            )
            logger.warning("Gemini vision failed (%s); using fallback description.", exc)
            return LLMCallResult(
                text="Restored vintage family photograph with balanced contrast and denoised detail.",
                model_used="fallback-vision",
                latency_ms=latency,
            )

    async def synthesize_narrative(
        self,
        query: str,
        memories: list[dict],
    ) -> LLMCallResult:
        """Synthesize a warm, strictly grounded family story citing [Memory #ID] and voice quotes."""
        t0 = time.perf_counter()
        if not memories:
            return LLMCallResult(
                text="No matching family memory found in your archive yet.",
                model_used="grounding-gate",
                latency_ms=0.0,
            )

        if not self.settings.gemini_api_key:
            lines: list[str] = ["From your family archive, here is what surfaces:"]
            for mem in memories[:3]:
                meta_parts = []
                if mem.get("approx_year"):
                    meta_parts.append(str(mem["approx_year"]))
                if mem.get("place"):
                    meta_parts.append(str(mem["place"]))
                if mem.get("occasion"):
                    meta_parts.append(str(mem["occasion"]))
                meta_label = ", ".join(meta_parts) if meta_parts else "undated"
                quote = (mem.get("transcript") or mem.get("ai_description") or "").strip()
                snippet = quote[:180] + ("..." if len(quote) > 180 else "")
                lines.append(f'• [Memory #{mem["id"]}] ({meta_label}): "{snippet}"')
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="fallback",
                model_used="fallback-story",
                task="synthesize_narrative",
                latency_ms=latency,
                status="demo_mode",
            )
            return LLMCallResult(
                text="\n".join(lines),
                model_used="fallback-story",
                latency_ms=latency,
            )

        context_blocks = []
        for mem in memories:
            context_blocks.append(
                f"[Memory #{mem['id']}]\n"
                f"Year: {mem.get('approx_year') or 'Unknown'} | "
                f"Place: {mem.get('place') or 'Unknown'} | "
                f"Occasion: {mem.get('occasion') or 'Everyday'} | "
                f"People: {', '.join(mem.get('people_tags') or []) or 'Unknown'}\n"
                f"Voice quote: \"{mem.get('transcript') or ''}\"\n"
                f"Visual description: {mem.get('ai_description') or ''}"
            )
        prompt = (
            "You are Yaadein, a warm, truthful family archivist. Answer the user's question "
            "using ONLY the provided family memories. Cite every claim inline as [Memory #ID] "
            "and quote original voice notes verbatim where helpful. Do NOT invent any detail.\n\n"
            f"Question: {query}\n\n"
            "Retrieved memories:\n" + "\n\n".join(context_blocks)
        )

        async def _call() -> tuple[str, int]:
            from google import genai  # type: ignore[import-not-found]

            client = genai.Client(api_key=self.settings.gemini_api_key)
            response = await asyncio.to_thread(
                client.models.generate_content,
                model=self.settings.gemini_story_model,
                contents=prompt,
            )
            text = (response.text or "").strip()
            usage = getattr(response, "usage_metadata", None)
            tokens = int(getattr(usage, "total_token_count", 0) or 0)
            return text, tokens

        try:
            text, tokens = await retry_with_backoff(_call, sleep_fn=self._sleep_fn)
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="gemini",
                model_used=self.settings.gemini_story_model,
                task="synthesize_narrative",
                latency_ms=latency,
                tokens_used=tokens,
            )
            return LLMCallResult(
                text=text,
                model_used=self.settings.gemini_story_model,
                latency_ms=latency,
                tokens_used=tokens,
            )
        except Exception as exc:
            latency = (time.perf_counter() - t0) * 1000
            self._log_call(
                provider="gemini",
                model_used="fallback-story",
                task="synthesize_narrative",
                latency_ms=latency,
                status=f"fallback:{type(exc).__name__}",
            )
            logger.warning("Gemini storytelling failed (%s); falling back to cited summary.", exc)
            fallback_lines = [
                f'• [Memory #{m["id"]}]: "{(m.get("transcript") or m.get("ai_description") or "")[:160]}"'
                for m in memories[:3]
            ]
            return LLMCallResult(
                text="From your archive:\n" + "\n".join(fallback_lines),
                model_used="fallback-story",
                latency_ms=latency,
            )
