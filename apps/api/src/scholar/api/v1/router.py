"""ScholarAI public API v1 router.

All public API routes live under ``/api/v1``. The foundation exposes only a
versioned liveness endpoint; business route modules arrive with later models.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["v1"])


@router.get("/health", summary="Versioned API liveness")
async def health() -> dict[str, str]:
    """Confirm the versioned API router is mounted."""
    return {"status": "ok"}
