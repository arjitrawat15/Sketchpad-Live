from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.embeddings import embed
from app.indexer import RoomNotFoundError, debug_search, index_room
from app.live_summary import get_live_summary
from app.llm import LLMTimeout, LLMUnavailable
from app.rag import answer_question, search_rooms
from app.security import verify_internal_token

router = APIRouter(
    tags=["ai"],
    dependencies=[Depends(verify_internal_token)],
)

MAX_EMBED_ITEMS = 64
MAX_EMBED_CHARS = 2000


class IndexRoomRequest(BaseModel):
    roomId: str = Field(..., min_length=1)

    @field_validator("roomId")
    @classmethod
    def validate_room_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("roomId must not be blank")
        return cleaned


class EmbedRequest(BaseModel):
    texts: list[str] = Field(..., max_length=MAX_EMBED_ITEMS)

    @field_validator("texts")
    @classmethod
    def validate_texts(cls, values: list[str]) -> list[str]:
        for idx, text in enumerate(values):
            if len(text) > MAX_EMBED_CHARS:
                raise ValueError(f"texts[{idx}] exceeds max length of {MAX_EMBED_CHARS} characters")
        return values


class DebugSearchRequest(BaseModel):
    roomId: str = Field(..., min_length=1)
    query: str = Field(..., min_length=1)
    k: int = Field(default=5, ge=1, le=50)

    @field_validator("roomId", "query")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value must not be blank")
        return cleaned


class AskRequest(BaseModel):
    roomId: str = Field(..., min_length=1)
    question: str = Field(..., min_length=1)

    @field_validator("roomId", "question")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Value must not be blank")
        return cleaned


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    roomIds: list[str] = Field(default_factory=list)
    k: int = Field(default=8, ge=1, le=50)

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("query must not be blank")
        return cleaned


class LiveSummaryRequest(BaseModel):
    roomId: str = Field(..., min_length=1)

    @field_validator("roomId")
    @classmethod
    def validate_room_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("roomId must not be blank")
        return cleaned


def _not_implemented(feature: str) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        content={"detail": "Not implemented yet", "feature": feature},
    )


@router.post("/index-room")
def index_room_route(payload: IndexRoomRequest) -> dict[str, int]:
    """Index chat messages and text shapes for a room into KnowledgeChunk."""
    try:
        return index_room(payload.roomId)
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post("/embed")
def embed_route(payload: EmbedRequest) -> dict[str, object]:
    """Generate 384-dim L2-normalised embeddings for up to 64 texts."""
    vectors = embed(payload.texts)
    dimensions = len(vectors[0]) if vectors else 384
    return {
        "embeddings": vectors,
        "dimensions": dimensions,
        "count": len(vectors),
    }


@router.post(
    "/debug-search",
    summary="Temporary cosine similarity search (debug only)",
    description="TEMPORARY debug endpoint for testing pgvector retrieval over KnowledgeChunk.",
    deprecated=True,
)
def debug_search_route(payload: DebugSearchRequest) -> dict[str, object]:
    """Temporary debug search restricted to a single room."""
    try:
        return debug_search(room_id=payload.roomId, query=payload.query, k=payload.k)
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post("/ask")
async def ask_route(
    payload: AskRequest,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> dict[str, object]:
    """Answer a question about a room using RAG over KnowledgeChunk and Ollama."""
    user_id = x_user_id.strip() if x_user_id and x_user_id.strip() else "anonymous"
    try:
        return await answer_question(
            room_id=payload.roomId,
            user_id=user_id,
            question=payload.question,
        )
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except LLMUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LLM unavailable. Is Ollama running?",
        ) from exc
    except LLMTimeout as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="LLM request timed out",
        ) from exc


@router.post("/search")
def search_route(
    payload: SearchRequest,
    x_user_id: Annotated[str | None, Header(alias="X-User-Id")] = None,
) -> dict[str, object]:
    """Semantic search over KnowledgeChunk restricted to the provided roomIds."""
    user_id = x_user_id.strip() if x_user_id and x_user_id.strip() else "anonymous"
    results = search_rooms(
        query=payload.query,
        room_ids=payload.roomIds,
        k=payload.k,
        user_id=user_id,
    )
    return {"results": results}


@router.post("/live-summary")
async def live_summary_route(payload: LiveSummaryRequest) -> dict[str, str]:
    """Return a cached or deterministic basic summary and asynchronously polish via Ollama."""
    try:
        return await get_live_summary(payload.roomId)
    except RoomNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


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


@router.post("/caption-snapshot")
async def caption_snapshot() -> JSONResponse:
    return _not_implemented("caption-snapshot")
