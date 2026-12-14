from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Unauthenticated liveness/readiness endpoint."""
    return {
        "status": "ok",
        "service": "ai-service",
        "version": "0.1.0",
    }
