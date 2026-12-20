from fastapi import APIRouter

from app.embeddings import is_model_loaded
from app.llm import get_cached_llm_reachable

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, object]:
    """Unauthenticated liveness/readiness endpoint; never loads models or blocks on I/O."""
    return {
        "status": "ok",
        "service": "ai-service",
        "version": "0.1.0",
        "model_loaded": is_model_loaded(),
        "llm_reachable": get_cached_llm_reachable(),
    }
