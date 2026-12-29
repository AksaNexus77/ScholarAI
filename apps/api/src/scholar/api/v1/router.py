"""ScholarAI public API v1 router.

All public API routes live under ``/api/v1``. The foundation exposes only a
versioned liveness endpoint; business route modules arrive with later models.
"""

from __future__ import annotations

from fastapi import APIRouter

from scholar.modules.ai.api.router import router as ai_router
from scholar.modules.applications.api.approval_router import router as approval_router
from scholar.modules.applications.api.router import router as applications_router
from scholar.modules.assessment.api.matching_router import router as matching_router
from scholar.modules.assessment.api.router import router as assessment_router
from scholar.modules.dashboard.api.router import router as dashboard_router
from scholar.modules.documents.api.router import router as documents_router
from scholar.modules.identity.api.router import router as auth_router
from scholar.modules.notifications.api.router import router as notifications_router
from scholar.modules.profiles.api.academic_router import router as academic_router
from scholar.modules.profiles.api.completion_router import router as completion_router
from scholar.modules.profiles.api.field_router import router as fields_router
from scholar.modules.profiles.api.language_router import router as language_router
from scholar.modules.profiles.api.professional_router import router as professional_router
from scholar.modules.profiles.api.router import router as profiles_router
from scholar.modules.scholarships.api.discovery_router import router as discovery_router
from scholar.modules.scholarships.api.verification_router import router as verification_router

router = APIRouter(tags=["v1"])
router.include_router(auth_router, prefix="/auth", tags=["auth"])
router.include_router(documents_router)
router.include_router(fields_router)
router.include_router(language_router)
router.include_router(professional_router)
router.include_router(academic_router)
router.include_router(completion_router)
router.include_router(profiles_router)
router.include_router(assessment_router, prefix="/assessment")
router.include_router(ai_router, prefix="/ai")
router.include_router(applications_router, prefix="/applications")
router.include_router(approval_router, prefix="/applications")
router.include_router(notifications_router, prefix="/notifications")
router.include_router(dashboard_router, prefix="/dashboard")
router.include_router(matching_router, prefix="/assessment")
router.include_router(discovery_router, prefix="/scholarships")
router.include_router(verification_router, prefix="/scholarships")


@router.get("/health", summary="Versioned API liveness")
async def health() -> dict[str, str]:
    """Confirm the versioned API router is mounted."""
    return {"status": "ok"}
