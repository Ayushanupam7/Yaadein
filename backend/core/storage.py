"""Media storage service supporting Supabase Storage with local /uploads fallback."""

from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

import httpx

from backend.core.config import Settings

logger = logging.getLogger(__name__)

_SAFE_EXT_RE = re.compile(r"^\.[a-zA-Z0-9]{1,8}$")


def _sanitize_extension(filename: str | None, fallback: str) -> str:
    if not filename:
        return fallback
    ext = Path(filename).suffix.lower()
    return ext if _SAFE_EXT_RE.match(ext) else fallback


class StorageService:
    """Uploads photos and voice notes to Supabase Storage or local disk fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.upload_dir = settings.upload_path

    async def save_bytes(
        self,
        data: bytes,
        *,
        folder: str,
        filename: str | None = None,
        content_type: str = "application/octet-stream",
        default_ext: str = ".bin",
    ) -> str:
        ext = _sanitize_extension(filename, default_ext)
        safe_folder = re.sub(r"[^a-zA-Z0-9_-]", "", folder) or "misc"
        object_name = f"{safe_folder}/{uuid.uuid4().hex}{ext}"

        if self.settings.has_supabase_storage:
            try:
                return await self._upload_supabase(object_name, data, content_type)
            except Exception as exc:
                logger.warning(
                    "Supabase Storage upload failed (%s); falling back to local disk.", exc
                )

        return self._save_local(object_name, data)

    def _save_local(self, object_name: str, data: bytes) -> str:
        target = (self.upload_dir / object_name).resolve()
        root = self.upload_dir.resolve()
        if not str(target).startswith(str(root)):
            raise ValueError("Resolved storage path escapes upload directory.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return f"/uploads/{object_name}"

    async def _upload_supabase(self, object_name: str, data: bytes, content_type: str) -> str:
        base_url = (self.settings.supabase_url or "").rstrip("/")
        bucket = self.settings.supabase_storage_bucket
        key = self.settings.supabase_key or ""
        upload_url = f"{base_url}/storage/v1/object/{bucket}/{object_name}"

        headers = {
            "Authorization": f"Bearer {key}",
            "apikey": key,
            "Content-Type": content_type,
            "x-upsert": "true",
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(upload_url, content=data, headers=headers)
            resp.raise_for_status()

        return f"{base_url}/storage/v1/object/public/{bucket}/{object_name}"

    def delete_local_if_exists(self, media_url: str | None) -> None:
        if not media_url or not media_url.startswith("/uploads/"):
            return
        rel = media_url.removeprefix("/uploads/").lstrip("/\\")
        target = (self.upload_dir / rel).resolve()
        root = self.upload_dir.resolve()
        if str(target).startswith(str(root)) and target.is_file():
            target.unlink(missing_ok=True)
