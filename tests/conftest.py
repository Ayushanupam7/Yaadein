"""Shared pytest fixtures for Yaadein 1.0 unit and FastAPI integration tests."""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from pathlib import Path

import cv2
import numpy as np
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Ensure safe demo defaults before importing app modules
os.environ.setdefault("AUTH_MODE", "demo")
os.environ.setdefault("SEED_DEMO_DATA", "false")
os.environ.setdefault("GROQ_API_KEY", "")
os.environ.setdefault("GEMINI_API_KEY", "")

from backend.api.routes import get_storage_service  # noqa: E402
from backend.core.config import Settings, get_settings  # noqa: E402
from backend.core.database import Base, get_db  # noqa: E402
from backend.core.storage import StorageService  # noqa: E402
from backend.main import create_app  # noqa: E402


def make_synthetic_vintage_jpeg(
    *,
    width: int = 240,
    height: int = 180,
    border: int = 24,
    with_border: bool = True,
) -> bytes:
    """Create a synthetic faded, noisy photo with optional white scanner borders."""
    img = np.full((height, width, 3), (95, 118, 150), dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (width - 40, height - 40), (50, 72, 110), -1)
    cv2.circle(img, (width // 2, height // 2), 34, (190, 185, 165), -1)
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 8, img.shape).astype(np.int16)
    noisy = np.clip(img.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    if with_border:
        noisy = cv2.copyMakeBorder(
            noisy,
            border,
            border,
            border,
            border,
            cv2.BORDER_CONSTANT,
            value=(248, 248, 245),
        )
    ok, buf = cv2.imencode(".jpg", noisy, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    assert ok
    return buf.tobytes()


@pytest.fixture
def sample_photo_bytes() -> bytes:
    return make_synthetic_vintage_jpeg()


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test_yaadein.db'}",
        upload_dir=str(upload_dir),
        auth_mode="demo",
        seed_demo_data=False,
        groq_api_key=None,
        gemini_api_key=None,
        grounding_threshold=0.45,
        use_torch_classifier=False,
    )


@pytest.fixture
async def db_session(test_settings: Settings) -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine(
        test_settings.database_url,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    async with session_factory() as session:
        yield session

    await engine.dispose()


@pytest.fixture
async def api_client(
    test_settings: Settings,
    db_session: AsyncSession,
) -> AsyncGenerator[AsyncClient, None]:
    app = create_app()

    async def _override_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    def _override_settings() -> Settings:
        return test_settings

    def _override_storage() -> StorageService:
        return StorageService(test_settings)

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = _override_settings
    app.dependency_overrides[get_storage_service] = _override_storage

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()
