"""REST API routes for Yaadein 1.0 (memories, hybrid RAG search, metrics, health)."""

from __future__ import annotations

import logging
import time
from typing import Annotated

import numpy as np
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy import desc, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import AuthenticatedUser, get_current_user
from backend.core.config import Settings, get_settings
from backend.core.database import get_db
from backend.core.storage import StorageService
from backend.models.db_models import Memory, SearchLog, User
from backend.schemas.api_schemas import (
    HealthResponse,
    MemoryResponse,
    MemoryUploadResponse,
    MetricsResponse,
    ModelRoutingSplit,
    ProcessingPipelineMeta,
    SearchRequest,
    SearchResponse,
)
from backend.services.classifier import OccasionClassifierService
from backend.services.cv_restore import restore_photo_bytes
from backend.services.llm_router import LLMRouterService
from backend.services.rag import HybridRAGService

logger = logging.getLogger(__name__)

router = APIRouter()

_ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
_MAX_UPLOAD_BYTES = 15 * 1024 * 1024  # 15 MB

# Module-level singletons lazily initialized so tests can override via app.dependency_overrides
_classifier_singleton: OccasionClassifierService | None = None


def get_storage_service(settings: Settings = Depends(get_settings)) -> StorageService:
    return StorageService(settings)


def get_llm_router(settings: Settings = Depends(get_settings)) -> LLMRouterService:
    return LLMRouterService(settings)


def get_classifier_service(
    settings: Settings = Depends(get_settings),
) -> OccasionClassifierService:
    global _classifier_singleton
    if _classifier_singleton is None:
        _classifier_singleton = OccasionClassifierService(
            use_torch=settings.use_torch_classifier,
            hf_model_name=settings.hf_classifier_model,
        )
    return _classifier_singleton


def get_rag_service(
    settings: Settings = Depends(get_settings),
    llm_router: LLMRouterService = Depends(get_llm_router),
) -> HybridRAGService:
    return HybridRAGService(settings, llm_router)


async def _ensure_user_row(session: AsyncSession, current_user: AuthenticatedUser) -> User:
    stmt = select(User).where(User.firebase_uid == current_user.firebase_uid)
    user = (await session.execute(stmt)).scalar_one_or_none()
    if user is None:
        user = User(
            firebase_uid=current_user.firebase_uid,
            name=current_user.name,
            email=current_user.email,
            family_id=current_user.family_id,
            role=current_user.role,
        )
        session.add(user)
        await session.flush()
    return user


@router.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check(
    session: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Health check endpoint for Google Cloud Run and Docker Compose."""
    db_status = "ok"
    try:
        await session.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("Health check DB error: %s", exc)
        db_status = "error"
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connectivity check failed.",
        ) from exc

    return HealthResponse(
        status="healthy",
        service=settings.app_name,
        database=db_status,
        auth_mode=settings.auth_mode,
        storage_backend="supabase" if settings.has_supabase_storage else "local",
    )


@router.post(
    "/api/memories/upload",
    response_model=MemoryUploadResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Memories"],
)
async def upload_memory(
    photo: Annotated[UploadFile, File(description="Family photo (JPEG, PNG, or WebP)")],
    audio: Annotated[UploadFile | None, File(description="Optional short voice note")] = None,
    caption: Annotated[str, Form(description="Optional caption or context note")] = "",
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
    llm_router: LLMRouterService = Depends(get_llm_router),
    classifier: OccasionClassifierService = Depends(get_classifier_service),
    rag: HybridRAGService = Depends(get_rag_service),
) -> MemoryUploadResponse:
    """Ingest a family photo + optional voice note through the full AI pipeline:

    restore -> transcribe -> extract -> classify -> describe -> embed -> store.
    """
    t0 = time.perf_counter()
    steps: list[str] = []

    if photo.content_type and photo.content_type.lower() not in _ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported photo format. Please upload JPEG, PNG, or WebP.",
        )

    photo_bytes = await photo.read()
    if not photo_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded photo file is empty.",
        )
    if len(photo_bytes) > _MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Photo exceeds 15 MB upload limit.",
        )

    # 1. OpenCV photo restoration (auto-crop, deskew, denoise, white-balance, LAB CLAHE)
    output_ext = ".png" if (photo.filename or "").lower().endswith(".png") else ".jpg"
    try:
        restoration = restore_photo_bytes(photo_bytes, output_ext=output_ext)
        restored_bytes = restoration.restored_bytes
        restored_ctype = restoration.content_type
        restoration_metrics = restoration.to_metrics_dict()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    steps.append("restore")

    image_url = await storage.save_bytes(
        photo_bytes,
        folder="originals",
        filename=photo.filename,
        content_type=photo.content_type or "image/jpeg",
        default_ext=".jpg",
    )
    restored_image_url = await storage.save_bytes(
        restored_bytes,
        folder="restored",
        filename=f"restored{output_ext}",
        content_type=restored_ctype,
        default_ext=output_ext,
    )

    # 2. Voice note storage + Groq Whisper transcription
    audio_url: str | None = None
    transcript_raw = ""
    transcription_model = "none"
    if audio is not None:
        audio_bytes = await audio.read()
        if audio_bytes:
            audio_url = await storage.save_bytes(
                audio_bytes,
                folder="audio",
                filename=audio.filename,
                content_type=audio.content_type or "audio/webm",
                default_ext=".webm",
            )
            tr_res = await llm_router.transcribe_audio(
                audio_bytes, filename=audio.filename or "voice_note.webm"
            )
            transcript_raw = tr_res.text
            transcription_model = tr_res.model_used
    steps.append("transcribe")

    combined_text = " ".join(p.strip() for p in [transcript_raw, caption] if p and p.strip())

    # 3. Groq strict Pydantic JSON extraction (Gemini fallback when Groq key is unset)
    extraction, extract_meta = await llm_router.extract_memory_metadata(combined_text)
    steps.append("extract")

    # 4. Gemini multimodal visual description of the restored photo
    vision_res = await llm_router.describe_photo(
        restored_bytes,
        mime_type=restored_ctype,
        context_hint=extraction.clean_transcript,
    )
    steps.append("describe")

    # 5. ML occasion classifier (fuse visual description when transcript/caption is sparse)
    classify_text = extraction.clean_transcript or combined_text
    if len(classify_text.split()) < 4:
        classify_text = f"{classify_text} {vision_res.text}".strip()
    clf_res = classifier.predict(classify_text, restored_bytes)
    occasion = extraction.occasion
    if occasion == "Everyday" and clf_res.occasion != "Everyday" and clf_res.confidence >= 0.30:
        occasion = clf_res.occasion  # type: ignore[assignment]
    steps.append("classify")

    # 6. Store memory record & generate/index 768-dim embedding
    user = await _ensure_user_row(session, current_user)
    memory = Memory(
        family_id=current_user.family_id,
        uploaded_by=user.id,
        image_url=image_url,
        restored_image_url=restored_image_url,
        audio_url=audio_url,
        transcript=extraction.clean_transcript or combined_text,
        ai_description=vision_res.text,
        occasion=occasion,
        approx_year=extraction.approx_year,
        place=extraction.place,
        people_tags=extraction.people_tags,
    )
    session.add(memory)
    await session.flush()

    embedding_model = await rag.index_memory(session, memory)
    steps.append("embed")

    await session.commit()
    await session.refresh(memory)
    steps.append("store")

    total_latency_ms = round((time.perf_counter() - t0) * 1000, 2)

    return MemoryUploadResponse(
        memory=MemoryResponse.model_validate(memory),
        pipeline=ProcessingPipelineMeta(
            steps=steps,
            restoration_metrics=restoration_metrics,
            classifier_backend=clf_res.backend_used,
            classifier_confidence=clf_res.confidence,
            transcription_model=transcription_model,
            extraction_model=extract_meta.model_used,
            vision_model=vision_res.model_used,
            embedding_model=embedding_model,
            latency_ms=total_latency_ms,
        ),
    )


@router.get("/api/memories", response_model=list[MemoryResponse], tags=["Memories"])
async def list_memories(
    occasion: str | None = Query(default=None, description="Filter by occasion"),
    year: int | None = Query(default=None, ge=1880, le=2035, description="Filter by approx year"),
    place: str | None = Query(default=None, description="Substring match on place"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> list[MemoryResponse]:
    """List family memories chronologically with optional metadata filters."""
    stmt = select(Memory).where(Memory.family_id == current_user.family_id)
    if occasion and occasion.lower() != "all":
        stmt = stmt.where(func.lower(Memory.occasion) == occasion.strip().lower())
    if year is not None:
        stmt = stmt.where(Memory.approx_year == year)
    if place:
        stmt = stmt.where(Memory.place.ilike(f"%{place.strip()}%"))

    # Order newest recorded years first, undated memories at the end
    stmt = stmt.order_by(
        Memory.approx_year.is_(None),
        desc(Memory.approx_year),
        desc(Memory.created_at),
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [MemoryResponse.model_validate(r) for r in rows]


@router.get("/api/memories/{memory_id}", response_model=MemoryResponse, tags=["Memories"])
async def get_memory(
    memory_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MemoryResponse:
    """Retrieve a single memory including before/after image URLs and voice transcript."""
    stmt = select(Memory).where(
        Memory.id == memory_id,
        Memory.family_id == current_user.family_id,
    )
    memory = (await session.execute(stmt)).scalar_one_or_none()
    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Memory #{memory_id} not found.",
        )
    return MemoryResponse.model_validate(memory)


@router.delete(
    "/api/memories/{memory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Memories"],
)
async def delete_memory(
    memory_id: int,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> None:
    """Delete a memory and cascade-delete its vector embeddings."""
    stmt = select(Memory).where(
        Memory.id == memory_id,
        Memory.family_id == current_user.family_id,
    )
    memory = (await session.execute(stmt)).scalar_one_or_none()
    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Memory #{memory_id} not found.",
        )

    storage.delete_local_if_exists(memory.image_url)
    storage.delete_local_if_exists(memory.restored_image_url)
    storage.delete_local_if_exists(memory.audio_url)

    await session.delete(memory)
    await session.commit()


@router.post("/api/search", response_model=SearchResponse, tags=["Search"])
async def search_memories(
    body: SearchRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
    rag: HybridRAGService = Depends(get_rag_service),
) -> SearchResponse:
    """Run hybrid RAG search with anti-hallucination grounding gate."""
    return await rag.search(
        session,
        query=body.query,
        family_id=current_user.family_id,
        occasion=body.occasion,
        year=body.year,
        place=body.place,
        top_k=body.top_k,
    )


@router.get("/api/metrics", response_model=MetricsResponse, tags=["Observability"])
async def get_metrics(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> MetricsResponse:
    """Return summary telemetry from memories and search_logs."""
    total_memories = int(
        (
            await session.execute(
                select(func.count(Memory.id)).where(Memory.family_id == current_user.family_id)
            )
        ).scalar_one()
    )

    occ_rows = (
        await session.execute(
            select(Memory.occasion, func.count(Memory.id))
            .where(Memory.family_id == current_user.family_id)
            .group_by(Memory.occasion)
        )
    ).all()
    memories_by_occasion = {str(occ): int(cnt) for occ, cnt in occ_rows}

    logs = (await session.execute(select(SearchLog))).scalars().all()
    total_searches = len(logs)

    if total_searches == 0:
        return MetricsResponse(
            total_memories=total_memories,
            total_searches=0,
            avg_latency_ms=0.0,
            p95_latency_ms=0.0,
            grounded_count=0,
            fallback_count=0,
            grounded_rate=0.0,
            fallback_rate=0.0,
            model_split=ModelRoutingSplit(groq_calls=0, gemini_calls=0, fallback_calls=0),
            memories_by_occasion=memories_by_occasion,
        )

    latencies = np.array([float(log.latency_ms) for log in logs], dtype=np.float64)
    avg_latency = round(float(latencies.mean()), 2)
    p95_latency = round(float(np.percentile(latencies, 95)), 2)

    grounded_count = sum(1 for log in logs if log.grounded)
    fallback_count = total_searches - grounded_count

    gemini_calls = sum(1 for log in logs if "gemini" in (log.model_used or "").lower())
    groq_calls = sum(
        1
        for log in logs
        if any(tok in (log.model_used or "").lower() for tok in ("groq", "llama", "whisper"))
    )
    # Every search also routes intent parsing through Groq in production; count those distinctly
    # when the search was processed with a Gemini/Groq model rather than fallback.
    intent_groq_calls = sum(
        1 for log in logs if "gemini" in (log.model_used or "").lower()
    )
    fallback_model_calls = sum(
        1
        for log in logs
        if any(tok in (log.model_used or "").lower() for tok in ("fallback", "grounding-gate"))
    )

    return MetricsResponse(
        total_memories=total_memories,
        total_searches=total_searches,
        avg_latency_ms=avg_latency,
        p95_latency_ms=p95_latency,
        grounded_count=grounded_count,
        fallback_count=fallback_count,
        grounded_rate=round(grounded_count / total_searches, 4),
        fallback_rate=round(fallback_count / total_searches, 4),
        model_split=ModelRoutingSplit(
            groq_calls=groq_calls + intent_groq_calls,
            gemini_calls=gemini_calls,
            fallback_calls=fallback_model_calls,
        ),
        memories_by_occasion=memories_by_occasion,
    )
