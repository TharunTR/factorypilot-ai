"""Health and readiness endpoints (database-free MVP phase)."""

from fastapi import APIRouter

from app import __version__
from app.core.config import get_settings
from app.schemas.health import HealthResponse, ReadinessResponse, SystemStatusResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Liveness probe — confirms the API process is running."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=__version__,
        environment=settings.app_env,
    )


@router.get("/ready", response_model=ReadinessResponse)
def readiness_check() -> ReadinessResponse:
    """Readiness probe — reports active storage mode (no database in current phase)."""
    settings = get_settings()
    return ReadinessResponse(
        status="ready",
        storage_mode=settings.storage_mode,
        database="deferred",
        sarvam_configured=settings.sarvam_configured,
    )


@router.get("/status", response_model=SystemStatusResponse)
def system_status() -> SystemStatusResponse:
    """Non-sensitive service status summary for the UI."""
    settings = get_settings()
    return SystemStatusResponse(
        service=settings.app_name,
        version=__version__,
        phase="Requirements & In-Memory MVP",
        storage_mode=settings.storage_mode,
        sarvam_configured=settings.sarvam_configured,
        models={
            "stt": settings.sarvam_stt_model,
            "llm": settings.sarvam_llm_model,
            "tts": settings.sarvam_tts_model,
            "vision": settings.sarvam_vision_model,
            "embeddings": settings.sarvam_embedding_model,
            "translate": settings.sarvam_translate_model,
            "prism": settings.sarvam_prism_model,
        },
    )
