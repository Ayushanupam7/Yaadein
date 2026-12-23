"""Integration tests for FastAPI REST endpoints and Firebase auth gating."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi import HTTPException
from httpx import AsyncClient

from backend.core.auth import get_current_user
from backend.core.config import Settings


async def test_health_endpoint(api_client: AsyncClient) -> None:
    resp = await api_client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["database"] == "ok"


async def test_upload_list_get_search_metrics_delete_lifecycle(
    api_client: AsyncClient,
    sample_photo_bytes: bytes,
) -> None:
    # 1. Upload memory
    files = {"photo": ("diwali_1998.jpg", sample_photo_bytes, "image/jpeg")}
    data = {"caption": "Diwali evening in Jaipur 1998 with Dadi and Dada on the terrace."}
    upload_resp = await api_client.post("/api/memories/upload", files=files, data=data)
    assert upload_resp.status_code == 201, upload_resp.text
    payload = upload_resp.json()
    mem_id = payload["memory"]["id"]
    assert payload["memory"]["occasion"] == "Festival"
    assert payload["memory"]["place"] == "Jaipur"
    assert payload["memory"]["approx_year"] == 1998
    assert "restore" in payload["pipeline"]["steps"]
    assert "embed" in payload["pipeline"]["steps"]

    # 2. List with occasion filter
    list_resp = await api_client.get("/api/memories", params={"occasion": "Festival"})
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert any(item["id"] == mem_id for item in items)

    # 3. Get single memory
    get_resp = await api_client.get(f"/api/memories/{mem_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == mem_id

    # 4. Hybrid RAG Search (grounded hit)
    search_resp = await api_client.post(
        "/api/search",
        json={"query": "Show me Diwali festival memories"},
    )
    assert search_resp.status_code == 200
    s_body = search_resp.json()
    assert s_body["grounded"] is True
    assert mem_id in s_body["cited_memory_ids"]

    # 5. Hybrid RAG Search (anti-hallucination gate miss)
    miss_resp = await api_client.post(
        "/api/search",
        json={"query": "rocket launch mission to mars"},
    )
    assert miss_resp.status_code == 200
    m_body = miss_resp.json()
    assert m_body["grounded"] is False
    assert m_body["answer"] == "No matching family memory found in your archive yet."

    # 6. Metrics endpoint reflects memories and search logs
    metrics_resp = await api_client.get("/api/metrics")
    assert metrics_resp.status_code == 200
    metrics = metrics_resp.json()
    assert metrics["total_memories"] == 1
    assert metrics["total_searches"] == 2
    assert metrics["grounded_count"] == 1
    assert metrics["fallback_count"] == 1

    # 7. Delete memory cascades and removes it
    del_resp = await api_client.delete(f"/api/memories/{mem_id}")
    assert del_resp.status_code == 204

    gone_resp = await api_client.get(f"/api/memories/{mem_id}")
    assert gone_resp.status_code == 404


async def test_firebase_auth_mode_rejects_missing_and_invalid_tokens() -> None:
    firebase_settings = Settings(auth_mode="firebase", firebase_project_id="demo-proj")

    with pytest.raises(HTTPException) as exc_missing:
        await get_current_user(authorization=None, settings=firebase_settings)
    assert exc_missing.value.status_code == 401

    with patch(
        "backend.core.auth.verify_firebase_token",
        side_effect=ValueError("invalid token"),
    ):
        with pytest.raises(HTTPException) as exc_bad:
            await get_current_user(authorization="Bearer bad-token", settings=firebase_settings)
        assert exc_bad.value.status_code == 401


async def test_firebase_auth_mode_accepts_verified_token() -> None:
    firebase_settings = Settings(auth_mode="firebase", firebase_project_id="demo-proj")
    fake_claims = {
        "uid": "fb-user-123",
        "name": "Meera Sharma",
        "email": "meera@example.com",
        "family_id": "sharma-fam",
        "role": "member",
    }
    with patch("backend.core.auth.verify_firebase_token", return_value=fake_claims):
        user = await get_current_user(
            authorization="Bearer valid-token",
            settings=firebase_settings,
        )
    assert user.firebase_uid == "fb-user-123"
    assert user.family_id == "sharma-fam"
    assert user.auth_provider == "firebase"
