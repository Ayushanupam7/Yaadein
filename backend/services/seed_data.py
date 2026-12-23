"""Demo seed data so Yaadein 1.0 starts with a warm, searchable family archive."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

import cv2
import numpy as np
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.core.auth import DEMO_USER
from backend.core.config import Settings
from backend.core.storage import StorageService
from backend.models.db_models import Memory, SearchLog, User
from backend.services.cv_restore import restore_photo_bytes
from backend.services.rag import HybridRAGService

logger = logging.getLogger(__name__)


SEED_MEMORIES = [
    {
        "occasion": "Festival",
        "approx_year": 1998,
        "place": "Jaipur",
        "people_tags": ["Dadi", "Dada", "Papa", "Meera"],
        "transcript": (
            "On Diwali night in Jaipur in 1998, Dadi lined the entire sandstone terrace "
            "with clay diyas while Dada handed out warm besan laddoos. We lit sparklers "
            "after puja and listened to old film songs echoing across the courtyard."
        ),
        "ai_description": (
            "Warm evening rooftop scene illuminated by rows of glowing earthen lamps along "
            "a weathered parapet, with multi-generational family members dressed in festive silk."
        ),
        "palette": ((46, 86, 152), (18, 34, 68), (225, 168, 86)),
    },
    {
        "occasion": "Travel",
        "approx_year": 2001,
        "place": "Shimla",
        "people_tags": ["Papa", "Maa", "Aarav", "Ananya"],
        "transcript": (
            "Our winter train trip to Shimla in 2001 was unforgettable. It started snowing "
            "right as we walked down Mall Road, and Papa bought roasted peanuts in paper "
            "cones while Ananya tried to catch snowflakes on her woollen mittens."
        ),
        "ai_description": (
            "Misty mountain ridge backdrop with pine trees dusted in snow; family members "
            "wrapped in knitted scarves and coats smiling beside a vintage railing."
        ),
        "palette": ((168, 152, 134), (92, 108, 122), (235, 224, 212)),
    },
    {
        "occasion": "Childhood",
        "approx_year": 2004,
        "place": "Lucknow",
        "people_tags": ["Aarav", "Rohan", "Nani"],
        "transcript": (
            "Summer holidays at Nani's house in Lucknow meant cycling around the neem tree "
            "every afternoon. Rohan taught me how to balance the red bicycle without training "
            "wheels, and afterward Nani always cut sweet Dasheri mangoes in the veranda."
        ),
        "ai_description": (
            "Sun-dappled courtyard bordered by leafy trees with a child balancing on a vintage "
            "red bicycle while relatives watch from a shaded stone step."
        ),
        "palette": ((76, 126, 98), (42, 74, 58), (218, 198, 146)),
    },
    {
        "occasion": "Portrait",
        "approx_year": 1979,
        "place": "Delhi",
        "people_tags": ["Dada", "Dadi"],
        "transcript": (
            "Dada and Dadi dressed up for this formal studio portrait in Karol Bagh in 1979. "
            "They kept the framed print above the teak cabinet for forty years. Dadi always "
            "joked that the photographer made them hold still for an eternity."
        ),
        "ai_description": (
            "Classic vintage studio portrait of a poised couple against a softly lit neutral "
            "backdrop, showing fine grain, formal attire, and gentle composed smiles."
        ),
        "palette": ((118, 114, 108), (64, 62, 58), (208, 200, 188)),
    },
    {
        "occasion": "Milestone",
        "approx_year": 2009,
        "place": "Pune",
        "people_tags": ["Ananya", "Maa", "Papa", "Aarav"],
        "transcript": (
            "Ananya's college graduation in Pune in 2009 was the proudest morning for our "
            "whole family. Maa wiped away tears when they called her name, and we celebrated "
            "with filter coffee and chocolate cake on the lawn outside the auditorium."
        ),
        "ai_description": (
            "Bright outdoor campus portrait capturing a proud graduate in ceremonial robe "
            "holding a rolled diploma surrounded by smiling family members in warm sunlight."
        ),
        "palette": ((104, 132, 162), (56, 72, 92), (228, 208, 174)),
    },
    {
        "occasion": "Travel",
        "approx_year": 2012,
        "place": "Goa",
        "people_tags": ["Aarav", "Ananya", "Kabir", "Priya"],
        "transcript": (
            "A spontaneous road trip to Goa in 2012 right after monsoon season. We watched "
            "amber sunset clouds reflect over the quiet beach in Palolem and ate grilled "
            "seafood by candlelight while talking about where life might take us next."
        ),
        "ai_description": (
            "Golden-hour coastal horizon framed by palm silhouettes and calm reflecting waves, "
            "capturing relaxed travelers laughing along the shoreline."
        ),
        "palette": ((196, 132, 92), (72, 94, 128), (242, 202, 152)),
    },
]


def _render_vintage_photo(
    title: str,
    subtitle: str,
    palette: tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]],
) -> bytes:
    """Create a realistic faded, bordered vintage photograph JPEG for Before/After demo."""
    w, h = 720, 500
    # Warm gradient sky/backdrop (BGR)
    c1 = np.array(palette[0][::-1], dtype=np.float32)
    c2 = np.array(palette[1][::-1], dtype=np.float32)
    accent = palette[2][::-1]

    y_grad = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    canvas = (c1 * (1.0 - y_grad) + c2 * y_grad).astype(np.uint8)
    canvas = np.repeat(canvas, w, axis=1)

    # Soft nostalgic light orb & horizon band
    cv2.circle(canvas, (int(w * 0.72), int(h * 0.30)), 88, accent, -1, lineType=cv2.LINE_AA)
    cv2.ellipse(
        canvas, (int(w * 0.5), int(h * 0.92)), (int(w * 0.75), 150), 0, 180, 360, c2.tolist(), -1
    )
    # Soft family silhouettes
    for x_pos, rad, body_h in [(240, 26, 90), (315, 30, 108), (395, 24, 82), (465, 28, 96)]:
        cv2.circle(canvas, (x_pos, 325 - body_h // 4), rad, (42, 38, 36), -1, lineType=cv2.LINE_AA)
        cv2.ellipse(
            canvas, (x_pos, 390), (rad + 14, body_h // 2), 0, 180, 360, (42, 38, 36), -1
        )

    # Subtle sepia haze + film grain to make OpenCV CLAHE restoration visibly crisper
    haze = np.full_like(canvas, (212, 224, 232), dtype=np.uint8)
    faded = cv2.addWeighted(canvas, 0.72, haze, 0.28, 0)
    rng = np.random.default_rng(abs(hash(title)) % 10000)
    noise = rng.normal(0, 7.5, faded.shape).astype(np.int16)
    noisy = np.clip(faded.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    # Add faded archival caption at bottom
    cv2.putText(
        noisy,
        title,
        (56, 445),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.95,
        (245, 238, 225),
        2,
        cv2.LINE_AA,
    )
    cv2.putText(
        noisy,
        subtitle,
        (56, 472),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (230, 220, 205),
        1,
        cv2.LINE_AA,
    )

    # Add faded white scanner border so auto-crop triggers cleanly
    bordered = cv2.copyMakeBorder(
        noisy, 28, 28, 32, 32, cv2.BORDER_CONSTANT, value=(240, 238, 232)
    )
    ok, encoded = cv2.imencode(".jpg", bordered, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    if not ok:
        raise RuntimeError("Failed to encode demo vintage image.")
    return encoded.tobytes()


async def seed_demo_data(
    session: AsyncSession,
    settings: Settings,
    storage: StorageService,
    rag: HybridRAGService,
) -> None:
    """Populate demo user, memories, embeddings, and sample search logs on an empty database."""
    if not settings.seed_demo_data:
        return

    count = (await session.execute(select(func.count(Memory.id)))).scalar_one()
    if count > 0:
        return

    # Ensure demo user exists
    user_stmt = select(User).where(User.firebase_uid == DEMO_USER.firebase_uid)
    user = (await session.execute(user_stmt)).scalar_one_or_none()
    if user is None:
        user = User(
            firebase_uid=DEMO_USER.firebase_uid,
            name=DEMO_USER.name,
            email=DEMO_USER.email,
            family_id=DEMO_USER.family_id,
            role=DEMO_USER.role,
        )
        session.add(user)
        await session.flush()

    for idx, item in enumerate(SEED_MEMORIES):
        title = f"{item['place']} ({item['approx_year']})"
        subtitle = f"{item['occasion']} — Yaadein Family Archive"
        raw_bytes = _render_vintage_photo(title, subtitle, item["palette"])
        orig_url = await storage.save_bytes(
            raw_bytes,
            folder="originals",
            filename=f"seed_{idx}.jpg",
            content_type="image/jpeg",
            default_ext=".jpg",
        )
        try:
            restored = restore_photo_bytes(raw_bytes, output_ext=".jpg")
            restored_bytes = restored.restored_bytes
        except Exception as exc:
            logger.warning("Seed photo restoration skipped (%s); reusing original.", exc)
            restored_bytes = raw_bytes
        restored_url = await storage.save_bytes(
            restored_bytes,
            folder="restored",
            filename=f"seed_{idx}_restored.jpg",
            content_type="image/jpeg",
            default_ext=".jpg",
        )

        mem = Memory(
            family_id=DEMO_USER.family_id,
            uploaded_by=user.id,
            image_url=orig_url,
            restored_image_url=restored_url,
            audio_url=None,
            transcript=item["transcript"],
            ai_description=item["ai_description"],
            occasion=item["occasion"],
            approx_year=item["approx_year"],
            place=item["place"],
            people_tags=item["people_tags"],
            created_at=datetime.now(UTC) - timedelta(days=30 - idx * 3),
        )
        session.add(mem)
        await session.flush()
        await rag.index_memory(session, mem)

    # Seed realistic telemetry rows for the Metrics dashboard
    now = datetime.now(UTC)
    sample_logs = [
        SearchLog(
            query="Show me Diwali and festival memories",
            filters_json='{"occasion":"Festival","year":null,"place":null}',
            top_similarity=0.81,
            model_used="gemini-2.5-flash",
            latency_ms=412.5,
            tokens_used=318,
            grounded=True,
            created_at=now - timedelta(hours=14),
        ),
        SearchLog(
            query="What stories mention travel?",
            filters_json='{"occasion":"Travel","year":null,"place":null}',
            top_similarity=0.76,
            model_used="gemini-2.5-flash",
            latency_ms=486.2,
            tokens_used=392,
            grounded=True,
            created_at=now - timedelta(hours=10),
        ),
        SearchLog(
            query="Where did Dadi and Dada take their portrait?",
            filters_json='{"occasion":"Portrait","year":null,"place":null}',
            top_similarity=0.73,
            model_used="gemini-2.5-flash",
            latency_ms=368.0,
            tokens_used=275,
            grounded=True,
            created_at=now - timedelta(hours=6),
        ),
        SearchLog(
            query="Did our family ever visit Antarctica?",
            filters_json='{"occasion":null,"year":null,"place":null}',
            top_similarity=0.14,
            model_used="grounding-gate",
            latency_ms=118.4,
            tokens_used=54,
            grounded=False,
            created_at=now - timedelta(hours=2),
        ),
    ]
    session.add_all(sample_logs)
    await session.commit()
    logger.info("Seeded %d demo memories and %d search logs.", len(SEED_MEMORIES), len(sample_logs))
