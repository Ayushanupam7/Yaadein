"""Tests for hybrid RAG retrieval and anti-hallucination grounding gate."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.config import Settings
from backend.models.db_models import Memory
from backend.services.llm_router import LLMRouterService
from backend.services.rag import (
    NO_MATCH_MESSAGE,
    HybridRAGService,
    compute_local_embedding,
    cosine_similarity,
)


def test_local_embedding_is_768_dim_normalized_and_semantic() -> None:
    v1 = compute_local_embedding("Diwali festival diyas lights terrace Jaipur")
    v2 = compute_local_embedding("Show me festival lamps celebration memories")
    v3 = compute_local_embedding("quantum mechanics lecture notes Zurich")

    assert len(v1) == 768
    assert cosine_similarity(v1, v2) > cosine_similarity(v1, v3)
    assert cosine_similarity(v1, v2) >= 0.45
    assert cosine_similarity(v1, v3) < 0.45


async def test_rag_hybrid_search_and_grounding_gate(
    db_session: AsyncSession,
    test_settings: Settings,
) -> None:
    router = LLMRouterService(test_settings)
    rag = HybridRAGService(test_settings, router)

    mem = Memory(
        family_id="demo-family",
        image_url="/uploads/originals/a.jpg",
        restored_image_url="/uploads/restored/a.jpg",
        transcript="On Diwali night in Jaipur in 1998, Dadi lit clay diyas on the terrace.",
        ai_description="Glowing earthen lamps along a sandstone rooftop at dusk.",
        occasion="Festival",
        approx_year=1998,
        place="Jaipur",
        people_tags=["Dadi"],
    )
    db_session.add(mem)
    await db_session.flush()
    await rag.index_memory(db_session, mem)
    await db_session.commit()

    # Positive query should ground & cite Memory #ID
    hit = await rag.search(
        db_session,
        query="Show me Diwali festival memories in Jaipur",
        family_id="demo-family",
    )
    assert hit.grounded is True
    assert hit.top_similarity >= 0.45
    assert mem.id in hit.cited_memory_ids
    assert f"[Memory #{mem.id}]" in hit.answer

    # Unrelated query must trigger grounding gate and NOT invoke synthesize_narrative
    with patch.object(router, "synthesize_narrative", new=AsyncMock()) as mocked_synth:
        miss = await rag.search(
            db_session,
            query="Did we go scuba diving in Antarctica?",
            family_id="demo-family",
        )
        assert miss.grounded is False
        assert miss.top_similarity < 0.45
        assert miss.answer == NO_MATCH_MESSAGE
        assert miss.model_used == "grounding-gate"
        mocked_synth.assert_not_awaited()
