from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.security import verify_internal_token

router = APIRouter(
    tags=["ai"],
    dependencies=[Depends(verify_internal_token)],
)


def _not_implemented(feature: str) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        content={"detail": "Not implemented yet", "feature": feature},
    )


@router.post("/ask")
async def ask() -> JSONResponse:
    return _not_implemented("ask")


@router.post("/generate-diagram")
async def generate_diagram() -> JSONResponse:
    return _not_implemented("generate-diagram")


@router.post("/cleanup-sketch")
async def cleanup_sketch() -> JSONResponse:
    return _not_implemented("cleanup-sketch")


@router.post("/explain")
async def explain() -> JSONResponse:
    return _not_implemented("explain")


@router.post("/summarize-room")
async def summarize_room() -> JSONResponse:
    return _not_implemented("summarize-room")


@router.get("/search")
async def search() -> JSONResponse:
    return _not_implemented("search")


@router.post("/caption-snapshot")
async def caption_snapshot() -> JSONResponse:
    return _not_implemented("caption-snapshot")
