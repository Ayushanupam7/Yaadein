"""Pydantic v2 schemas for API contracts and strict LLM JSON extraction."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

OccasionType = Literal["Festival", "Travel", "Childhood", "Portrait", "Milestone", "Everyday"]
VALID_OCCASIONS: tuple[str, ...] = (
    "Festival",
    "Travel",
    "Childhood",
    "Portrait",
    "Milestone",
    "Everyday",
)


class MemoryExtraction(BaseModel):
    """Strict structured JSON schema validated from Groq extraction output."""

    people_tags: list[str] = Field(default_factory=list, max_length=20)
    place: str | None = Field(default=None, max_length=200)
    approx_year: int | None = Field(default=None, ge=1880, le=2035)
    occasion: OccasionType = "Everyday"
    clean_transcript: str = Field(default="", max_length=4000)

    @field_validator("occasion", mode="before")
    @classmethod
    def _normalize_occasion(cls, v: object) -> str:
        if isinstance(v, str):
            candidate = v.strip().title()
            if candidate in VALID_OCCASIONS:
                return candidate
        return "Everyday"

    @field_validator("people_tags", mode="before")
    @classmethod
    def _clean_people(cls, v: object) -> list[str]:
        if not isinstance(v, list):
            return []
        seen: set[str] = set()
        cleaned: list[str] = []
        for item in v:
            name = str(item).strip()
            if name and name.lower() not in seen:
                seen.add(name.lower())
                cleaned.append(name)
        return cleaned


class SearchIntent(BaseModel):
    """Parsed semantic query and SQL metadata filters from Groq intent router."""

    semantic_query: str = Field(min_length=1, max_length=500)
    occasion: OccasionType | None = None
    approx_year: int | None = Field(default=None, ge=1880, le=2035)
    place: str | None = Field(default=None, max_length=200)

    @field_validator("occasion", mode="before")
    @classmethod
    def _normalize_optional_occasion(cls, v: object) -> str | None:
        if v is None or v == "":
            return None
        if isinstance(v, str):
            candidate = v.strip().title()
            if candidate in VALID_OCCASIONS:
                return candidate
        return None


class MemoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    family_id: str
    uploaded_by: int | None = None
    image_url: str
    restored_image_url: str
    audio_url: str | None = None
    transcript: str
    ai_description: str
    occasion: str
    approx_year: int | None = None
    place: str | None = None
    people_tags: list[str] = Field(default_factory=list)
    created_at: datetime


class ProcessingPipelineMeta(BaseModel):
    steps: list[str]
    restoration_metrics: dict[str, float | bool] = Field(default_factory=dict)
    classifier_backend: str = "sklearn"
    classifier_confidence: float = 0.0
    transcription_model: str = "none"
    extraction_model: str = "none"
    vision_model: str = "none"
    embedding_model: str = "none"
    latency_ms: float = 0.0


class MemoryUploadResponse(BaseModel):
    memory: MemoryResponse
    pipeline: ProcessingPipelineMeta


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500)
    occasion: OccasionType | None = None
    year: int | None = Field(default=None, ge=1880, le=2035)
    place: str | None = Field(default=None, max_length=200)
    top_k: int = Field(default=5, ge=1, le=20)


class MatchedMemoryCard(BaseModel):
    memory: MemoryResponse
    similarity: float
    keyword_score: float = 0.0
    hybrid_score: float = 0.0


class SearchResponse(BaseModel):
    query: str
    answer: str
    grounded: bool
    top_similarity: float
    threshold: float
    cited_memory_ids: list[int] = Field(default_factory=list)
    matches: list[MatchedMemoryCard] = Field(default_factory=list)
    filters_applied: dict[str, str | int | None] = Field(default_factory=dict)
    model_used: str
    intent_model: str
    latency_ms: float
    tokens_used: int = 0


class ModelRoutingSplit(BaseModel):
    groq_calls: int
    gemini_calls: int
    fallback_calls: int


class MetricsResponse(BaseModel):
    total_memories: int
    total_searches: int
    avg_latency_ms: float
    p95_latency_ms: float
    grounded_count: int
    fallback_count: int
    grounded_rate: float
    fallback_rate: float
    model_split: ModelRoutingSplit
    memories_by_occasion: dict[str, int] = Field(default_factory=dict)


class HealthResponse(BaseModel):
    status: str
    service: str
    database: str
    auth_mode: str
    storage_backend: str
