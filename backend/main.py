"""FastAPI entrypoint for Yaadein 1.0 — Living Family Archive & Storyteller."""

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.api.routes import router
from backend.core.config import get_settings
from backend.core.database import dispose_engine, get_session_factory, init_db
from backend.core.logging_utils import configure_logging
from backend.core.storage import StorageService
from backend.services.llm_router import LLMRouterService
from backend.services.rag import HybridRAGService
from backend.services.seed_data import seed_demo_data

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    await init_db()

    session_factory = get_session_factory()
    async with session_factory() as session:
        try:
            storage = StorageService(settings)
            llm_router = LLMRouterService(settings)
            rag = HybridRAGService(settings, llm_router)
            await seed_demo_data(session, settings, storage, rag)
        except Exception as exc:
            logger.warning("Demo data seeding skipped due to error: %s", exc)
            await session.rollback()

    logger.info("%s ready (env=%s, auth_mode=%s).", settings.app_name, settings.app_env, settings.auth_mode)
    yield
    await dispose_engine()


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title="Yaadein 1.0 API",
        description=(
            "Living Family Archive & Storyteller — turns old family photos and short "
            "voice notes into a searchable, citation-backed family timeline."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list or ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Local media fallback mount (unused when Supabase Storage serves public URLs)
    settings.upload_path.mkdir(parents=True, exist_ok=True)
    application.mount("/uploads", StaticFiles(directory=str(settings.upload_path)), name="uploads")

    application.include_router(router)
    return application


app = create_app()
