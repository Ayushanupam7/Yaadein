"""Application configuration loaded exclusively from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    """Ensure PostgreSQL URLs use the async-compatible psycopg v3 dialect."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    return cleaned


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Yaadein 1.0"
    app_env: str = "development"
    port: int = 8080
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Auth
    auth_mode: str = "demo"  # "demo" | "firebase"
    firebase_project_id: str | None = None

    # Database (Supabase / local pgvector PostgreSQL)
    database_url: str = "postgresql+psycopg://yaadein:yaadein_dev@localhost:5432/yaadein"

    # Storage (Supabase Storage optional, local /uploads fallback)
    supabase_url: str | None = None
    supabase_key: str | None = None
    supabase_storage_bucket: str = "yaadein-media"
    upload_dir: str = "uploads"

    # Dual-LLM APIs
    groq_api_key: str | None = None
    groq_whisper_model: str = "whisper-large-v3-turbo"
    groq_chat_model: str = "openai/gpt-oss-20b"

    gemini_api_key: str | None = None
    gemini_vision_model: str = "gemini-3.5-flash-lite"
    gemini_story_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"

    # RAG & ML
    embedding_dim: int = 768
    grounding_threshold: float = 0.45
    use_torch_classifier: bool = False
    hf_classifier_model: str = "facebook/bart-large-mnli"
    seed_demo_data: bool = True

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_db_url(cls, value: str) -> str:
        return normalize_database_url(value)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def has_supabase_storage(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
