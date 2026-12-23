"""Firebase Auth ID token verification with a clean local demo mode bypass."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Literal

from fastapi import Depends, Header, HTTPException, status

from backend.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

_firebase_initialized = False


@dataclass(frozen=True)
class AuthenticatedUser:
    firebase_uid: str
    name: str
    email: str
    family_id: str
    role: Literal["admin", "member"] = "member"
    auth_provider: str = "demo"


DEMO_USER = AuthenticatedUser(
    firebase_uid="demo-uid-aarav",
    name="Aarav Sharma",
    email="aarav@yaadein.family",
    family_id="demo-family",
    role="admin",
    auth_provider="demo",
)


def _ensure_firebase_app(project_id: str | None) -> None:
    global _firebase_initialized
    if _firebase_initialized:
        return
    try:
        import firebase_admin  # type: ignore[import-untyped]

        if not firebase_admin._apps:
            options = {"projectId": project_id} if project_id else None
            firebase_admin.initialize_app(options=options)
        _firebase_initialized = True
    except ImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="firebase-admin is not installed on the server.",
        ) from exc


def verify_firebase_token(id_token: str, project_id: str | None = None) -> dict:
    """Verify a Firebase ID token and return its decoded claims."""
    _ensure_firebase_app(project_id)
    from firebase_admin import auth as firebase_auth  # type: ignore[import-untyped]

    return firebase_auth.verify_id_token(id_token)


async def get_current_user(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """FastAPI dependency returning the verified user or demo user when AUTH_MODE=demo."""
    if settings.auth_mode.lower() == "demo":
        return DEMO_USER

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        claims = verify_firebase_token(token, project_id=settings.firebase_project_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("Firebase token verification failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Firebase ID token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    uid = str(claims.get("uid") or claims.get("sub") or "")
    if not uid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject identifier.",
        )

    family_id = str(claims.get("family_id") or f"family-{uid[:8]}")
    role_raw = str(claims.get("role") or "member")
    role: Literal["admin", "member"] = "admin" if role_raw == "admin" else "member"

    return AuthenticatedUser(
        firebase_uid=uid,
        name=str(claims.get("name") or claims.get("email") or "Family Member"),
        email=str(claims.get("email") or f"{uid}@yaadein.family"),
        family_id=family_id,
        role=role,
        auth_provider="firebase",
    )
