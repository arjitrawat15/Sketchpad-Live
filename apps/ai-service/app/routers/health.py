from fastapi import APIRouter

from app.embeddings import is_model_loaded

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, object]:
    """Unauthenticated liveness/readiness endpoint; never loads the embedding model."""
    return {
        "status": "ok",
        "service": "ai-service",
        "version": "0.1.0",
        "model_loaded": is_model_loaded(),
    }
