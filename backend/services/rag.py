"""Hybrid RAG service combining pgvector cosine search, SQL filters, and grounding gate.

Anti-hallucination gate:
If top_similarity < GROUNDING_THRESHOLD (default 0.45), the LLM is NOT invoked to invent
a story; instead the API returns:
    "No matching family memory found in your archive yet."
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import Settings
from backend.models.db_models import EMBEDDING_DIM, Memory, MemoryEmbedding, SearchLog
from backend.schemas.api_schemas import (
    MatchedMemoryCard,
    MemoryResponse,
    SearchResponse,
)
from backend.services.llm_router import LLMRouterService

logger = logging.getLogger(__name__)

NO_MATCH_MESSAGE = "No matching family memory found in your archive yet."

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "a",
    "an",
    "the",
    "is",
    "are",
    "was",
    "were",
    "what",
    "when",
    "where",
    "who",
    "which",
    "show",
    "me",
    "tell",
    "about",
    "my",
    "our",
    "family",
    "memory",
    "memories",
    "photo",
    "photos",
    "story",
    "stories",
    "mention",
    "mentions",
    "from",
    "in",
    "on",
    "at",
    "to",
    "of",
    "for",
    "with",
    "and",
    "or",
    "did",
    "do",
    "we",
    "any",
    "all",
}

# Lightweight semantic synonym groups so deterministic demo embeddings match conceptually
_CONCEPT_CLUSTERS: dict[str, tuple[str, ...]] = {
    "festival_cluster": (
        "festival",
        "festivals",
        "diwali",
        "deepavali",
        "diya",
        "diyas",
        "lights",
        "lamps",
        "rangoli",
        "holi",
        "colors",
        "eid",
        "puja",
        "navratri",
        "christmas",
        "fireworks",
        "celebration",
        "sweets",
    ),
    "travel_cluster": (
        "travel",
        "trip",
        "trips",
        "vacation",
        "holiday",
        "journey",
        "shimla",
        "goa",
        "jaipur",
        "kerala",
        "darjeeling",
        "train",
        "mountain",
        "mountains",
        "snow",
        "beach",
        "fort",
        "hills",
        "road",
        "backwaters",
        "houseboat",
    ),
    "childhood_cluster": (
        "childhood",
        "kid",
        "kids",
        "child",
        "children",
        "school",
        "bicycle",
        "cycle",
        "cricket",
        "playground",
        "park",
        "toddler",
        "baby",
        "mango",
        "growing",
    ),
    "milestone_cluster": (
        "milestone",
        "wedding",
        "marriage",
        "bride",
        "groom",
        "birthday",
        "cake",
        "candles",
        "graduation",
        "convocation",
        "anniversary",
        "jubilee",
        "house",
        "ceremony",
    ),
    "portrait_cluster": (
        "portrait",
        "studio",
        "headshot",
        "framed",
        "pose",
        "couple",
        "vintage",
        "monochrome",
        "saree",
    ),
    "everyday_cluster": (
        "everyday",
        "sunday",
        "lunch",
        "chai",
        "tea",
        "veranda",
        "kitchen",
        "rain",
        "rainy",
        "pakora",
        "garden",
        "balcony",
        "newspaper",
        "home",
    ),
    "elders_cluster": (
        "dadi",
        "dada",
        "nani",
        "nana",
        "grandma",
        "grandpa",
        "grandmother",
        "grandfather",
        "elders",
    ),
}


def _tokenize(raw: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall((raw or "").lower()) if len(t) > 1 and t not in _STOPWORDS]


def _hash_index(token: str, dim: int) -> int:
    digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
    return int.from_bytes(digest, "big") % dim


def compute_local_embedding(raw_text: str, dim: int = EMBEDDING_DIM) -> list[float]:
    """Deterministic L2-normalized 768-dim fallback embedding with concept clustering."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = _tokenize(raw_text)
    if not tokens:
        return vec.tolist()

    # Reserve dimensions 0..63 for high-signal semantic concept clusters
    token_set = set(tokens)
    for cluster_name, terms in _CONCEPT_CLUSTERS.items():
        overlap = sum(1 for t in terms if t in token_set)
        if overlap > 0:
            slot = _hash_index(cluster_name, 64)
            vec[slot] += 4.5 * float(np.sqrt(overlap))

    # Map individual tokens & character trigrams into remaining 704 dimensions (sublinear TF)
    body_dim = dim - 64
    token_counts: dict[str, int] = {}
    for tok in tokens:
        token_counts[tok] = token_counts.get(tok, 0) + 1
    for tok, count in token_counts.items():
        weight = 1.0 + float(np.log1p(count - 1))
        slot = 64 + _hash_index(tok, body_dim)
        sign = 1.0 if (_hash_index(f"s:{tok}", 2) == 0) else -1.0
        vec[slot] += sign * weight
        if len(tok) >= 4:
            for i in range(len(tok) - 2):
                tri = tok[i : i + 3]
                tslot = 64 + _hash_index(f"tri:{tri}", body_dim)
                vec[tslot] += 0.28 * weight

    norm = float(np.linalg.norm(vec))
    if norm > 1e-8:
        vec /= norm
    return vec.tolist()


def cosine_similarity(a: list[float], b: list[float]) -> float:
    va = np.asarray(a, dtype=np.float32)
    vb = np.asarray(b, dtype=np.float32)
    na = float(np.linalg.norm(va))
    nb = float(np.linalg.norm(vb))
    if na < 1e-8 or nb < 1e-8:
        return 0.0
    return float(np.clip(np.dot(va, vb) / (na * nb), -1.0, 1.0))


def compute_keyword_score(query: str, text_blob: str) -> float:
    q_tokens = set(_tokenize(query))
    if not q_tokens:
        return 0.0
    d_tokens = set(_tokenize(text_blob))
    if not d_tokens:
        return 0.0
    return len(q_tokens & d_tokens) / len(q_tokens)


def build_memory_chunk(
    *,
    transcript: str,
    ai_description: str,
    occasion: str,
    approx_year: int | None,
    place: str | None,
    people_tags: list[str],
) -> str:
    parts = [
        f"Occasion: {occasion}",
        f"Year: {approx_year}" if approx_year else "",
        f"Place: {place}" if place else "",
        f"People: {', '.join(people_tags)}" if people_tags else "",
        f"Story: {transcript}" if transcript else "",
        f"Visual: {ai_description}" if ai_description else "",
    ]
    return " | ".join(p for p in parts if p)


async def generate_embedding(
    text_input: str,
    settings: Settings,
) -> tuple[list[float], str]:
    """Generate a 768-dim embedding via Gemini text-embedding-004 or deterministic fallback."""
    if not settings.gemini_api_key:
        return compute_local_embedding(text_input, settings.embedding_dim), "local-hash-768"

    try:
        from google import genai  # type: ignore[import-not-found]
        from google.genai import types  # type: ignore[import-not-found]

        client = genai.Client(api_key=settings.gemini_api_key)
        response = await asyncio.to_thread(
            client.models.embed_content,
            model=settings.gemini_embedding_model,
            contents=text_input,
            config=types.EmbedContentConfig(output_dimensionality=settings.embedding_dim),
        )
        values = list(response.embeddings[0].values)
        if len(values) != settings.embedding_dim:
            raise ValueError(f"Expected {settings.embedding_dim} dims, got {len(values)}")
        return [float(x) for x in values], settings.gemini_embedding_model
    except Exception as exc:
        logger.warning("Gemini embedding failed (%s); using deterministic local fallback.", exc)
        return compute_local_embedding(text_input, settings.embedding_dim), "local-hash-768"


@dataclass
class RetrievedCandidate:
    memory: Memory
    similarity: float
    keyword_score: float
    hybrid_score: float


class HybridRAGService:
    """Performs hybrid pgvector + SQL filtering with an anti-hallucination grounding gate."""

    def __init__(self, settings: Settings, llm_router: LLMRouterService) -> None:
        self.settings = settings
        self.llm_router = llm_router

    async def index_memory(self, session: AsyncSession, memory: Memory) -> str:
        chunk_text = build_memory_chunk(
            transcript=memory.transcript,
            ai_description=memory.ai_description,
            occasion=memory.occasion,
            approx_year=memory.approx_year,
            place=memory.place,
            people_tags=memory.people_tags,
        )
        embedding, model_used = await generate_embedding(chunk_text, self.settings)
        row = MemoryEmbedding(
            memory_id=memory.id,
            chunk_text=chunk_text,
            embedding=embedding,
        )
        session.add(row)
        return model_used

    async def retrieve_candidates(
        self,
        session: AsyncSession,
        *,
        query: str,
        family_id: str,
        occasion: str | None = None,
        year: int | None = None,
        place: str | None = None,
        top_k: int = 5,
    ) -> list[RetrievedCandidate]:
        query_vec, _embed_model = await generate_embedding(query, self.settings)
        bind = session.get_bind()
        dialect_name = bind.dialect.name if bind is not None else "sqlite"

        if dialect_name == "postgresql":
            return await self._retrieve_postgres_pgvector(
                session,
                query=query,
                query_vec=query_vec,
                family_id=family_id,
                occasion=occasion,
                year=year,
                place=place,
                top_k=top_k,
            )
        return await self._retrieve_sqlite_numpy(
            session,
            query=query,
            query_vec=query_vec,
            family_id=family_id,
            occasion=occasion,
            year=year,
            place=place,
            top_k=top_k,
        )

    async def _retrieve_postgres_pgvector(
        self,
        session: AsyncSession,
        *,
        query: str,
        query_vec: list[float],
        family_id: str,
        occasion: str | None,
        year: int | None,
        place: str | None,
        top_k: int,
    ) -> list[RetrievedCandidate]:
        vec_literal = "[" + ",".join(f"{x:.6f}" for x in query_vec) + "]"
        conditions = ["m.family_id = :family_id"]
        params: dict[str, object] = {
            "family_id": family_id,
            "query_vec": vec_literal,
            "limit": top_k * 3,
        }
        if occasion:
            conditions.append("m.occasion = :occasion")
            params["occasion"] = occasion
        if year is not None:
            conditions.append("m.approx_year = :year")
            params["year"] = year
        if place:
            conditions.append("LOWER(COALESCE(m.place, '')) LIKE :place")
            params["place"] = f"%{place.lower()}%"

        where_clause = " AND ".join(conditions)
        sql = text(
            f"""
            SELECT m.id, e.chunk_text, 1 - (e.embedding <=> CAST(:query_vec AS vector)) AS similarity
            FROM memory_embeddings e
            JOIN memories m ON m.id = e.memory_id
            WHERE {where_clause}
            ORDER BY e.embedding <=> CAST(:query_vec AS vector) ASC
            LIMIT :limit
            """
        )
        rows = (await session.execute(sql, params)).all()
        if not rows:
            return []

        ids = [int(r.id) for r in rows]
        memories_map = {
            m.id: m
            for m in (await session.execute(select(Memory).where(Memory.id.in_(ids)))).scalars().all()
        }

        candidates: list[RetrievedCandidate] = []
        seen: set[int] = set()
        for r in rows:
            mem = memories_map.get(int(r.id))
            if not mem or mem.id in seen:
                continue
            seen.add(mem.id)
            sim = float(np.clip(r.similarity, 0.0, 1.0))
            kw = compute_keyword_score(query, r.chunk_text)
            hybrid = round(0.75 * sim + 0.25 * kw, 4)
            candidates.append(
                RetrievedCandidate(
                    memory=mem,
                    similarity=round(sim, 4),
                    keyword_score=round(kw, 4),
                    hybrid_score=hybrid,
                )
            )
        candidates.sort(key=lambda c: c.hybrid_score, reverse=True)
        return candidates[:top_k]

    async def _retrieve_sqlite_numpy(
        self,
        session: AsyncSession,
        *,
        query: str,
        query_vec: list[float],
        family_id: str,
        occasion: str | None,
        year: int | None,
        place: str | None,
        top_k: int,
    ) -> list[RetrievedCandidate]:
        stmt = (
            select(Memory, MemoryEmbedding)
            .join(MemoryEmbedding, MemoryEmbedding.memory_id == Memory.id)
            .where(Memory.family_id == family_id)
        )
        if occasion:
            stmt = stmt.where(Memory.occasion == occasion)
        if year is not None:
            stmt = stmt.where(Memory.approx_year == year)
        if place:
            stmt = stmt.where(Memory.place.ilike(f"%{place}%"))

        rows = (await session.execute(stmt)).all()
        candidates: list[RetrievedCandidate] = []
        seen: set[int] = set()
        for mem, emb in rows:
            if mem.id in seen:
                continue
            seen.add(mem.id)
            sim = max(0.0, cosine_similarity(query_vec, emb.embedding))
            kw = compute_keyword_score(query, emb.chunk_text)
            hybrid = round(0.75 * sim + 0.25 * kw, 4)
            candidates.append(
                RetrievedCandidate(
                    memory=mem,
                    similarity=round(sim, 4),
                    keyword_score=round(kw, 4),
                    hybrid_score=hybrid,
                )
            )
        candidates.sort(key=lambda c: c.hybrid_score, reverse=True)
        return candidates[:top_k]

    async def search(
        self,
        session: AsyncSession,
        *,
        query: str,
        family_id: str,
        occasion: str | None = None,
        year: int | None = None,
        place: str | None = None,
        top_k: int = 5,
    ) -> SearchResponse:
        """Execute full intent parse -> hybrid search -> grounding gate -> narrative synthesis."""
        t0 = time.perf_counter()
        intent, intent_meta = await self.llm_router.parse_search_intent(query)

        eff_occasion = occasion or intent.occasion
        eff_year = year if year is not None else intent.approx_year
        eff_place = place or intent.place
        semantic_query = intent.semantic_query or query

        candidates = await self.retrieve_candidates(
            session,
            query=semantic_query,
            family_id=family_id,
            occasion=eff_occasion,
            year=eff_year,
            place=eff_place,
            top_k=top_k,
        )

        filters_applied: dict[str, str | int | None] = {
            "occasion": eff_occasion,
            "year": eff_year,
            "place": eff_place,
        }

        top_similarity = max((c.similarity for c in candidates), default=0.0)
        threshold = self.settings.grounding_threshold

        # Anti-hallucination Grounding Gate: NEVER call synthesis LLM below threshold
        if not candidates or top_similarity < threshold:
            total_latency = (time.perf_counter() - t0) * 1000
            log_row = SearchLog(
                query=query,
                filters_json=json.dumps(filters_applied),
                top_similarity=top_similarity,
                model_used="grounding-gate",
                latency_ms=round(total_latency, 2),
                tokens_used=intent_meta.tokens_used,
                grounded=False,
            )
            session.add(log_row)
            await session.commit()
            return SearchResponse(
                query=query,
                answer=NO_MATCH_MESSAGE,
                grounded=False,
                top_similarity=round(top_similarity, 4),
                threshold=threshold,
                cited_memory_ids=[],
                matches=[],
                filters_applied=filters_applied,
                model_used="grounding-gate",
                intent_model=intent_meta.model_used,
                latency_ms=round(total_latency, 2),
                tokens_used=intent_meta.tokens_used,
            )

        memory_dicts = [
            {
                "id": c.memory.id,
                "approx_year": c.memory.approx_year,
                "place": c.memory.place,
                "occasion": c.memory.occasion,
                "people_tags": c.memory.people_tags,
                "transcript": c.memory.transcript,
                "ai_description": c.memory.ai_description,
            }
            for c in candidates
        ]
        synth = await self.llm_router.synthesize_narrative(query, memory_dicts)
        total_latency = (time.perf_counter() - t0) * 1000
        total_tokens = intent_meta.tokens_used + synth.tokens_used

        cited_ids = [int(x) for x in re.findall(r"\[Memory\s+#(\d+)\]", synth.text)]
        valid_ids = {c.memory.id for c in candidates}
        cited_ids = list(dict.fromkeys([i for i in cited_ids if i in valid_ids]))
        if not cited_ids:
            cited_ids = [candidates[0].memory.id]

        session.add(
            SearchLog(
                query=query,
                filters_json=json.dumps(filters_applied),
                top_similarity=top_similarity,
                model_used=synth.model_used,
                latency_ms=round(total_latency, 2),
                tokens_used=total_tokens,
                grounded=True,
            )
        )
        await session.commit()

        return SearchResponse(
            query=query,
            answer=synth.text,
            grounded=True,
            top_similarity=round(top_similarity, 4),
            threshold=threshold,
            cited_memory_ids=cited_ids,
            matches=[
                MatchedMemoryCard(
                    memory=MemoryResponse.model_validate(c.memory),
                    similarity=c.similarity,
                    keyword_score=c.keyword_score,
                    hybrid_score=c.hybrid_score,
                )
                for c in candidates
            ],
            filters_applied=filters_applied,
            model_used=synth.model_used,
            intent_model=intent_meta.model_used,
            latency_ms=round(total_latency, 2),
            tokens_used=total_tokens,
        )
