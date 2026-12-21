from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from pgvector import Vector

from app.board_describer import describe_board, split_board_chunks
from app.db import get_connection
from app.embeddings import embed

MIN_TEXT_LENGTH = 3


class RoomNotFoundError(Exception):
    """Raised when a target room does not exist in PostgreSQL."""

    def __init__(self, room_id: str) -> None:
        super().__init__(f"Room not found: {room_id}")
        self.room_id = room_id


@dataclass(frozen=True)
class ChunkCandidate:
    source_type: str
    source_id: str
    content: str


def extract_chat_text(message: Any) -> str | None:
    """Return trimmed chat text if at least 3 characters, else None."""
    if not isinstance(message, str):
        return None
    cleaned = message.strip()
    if len(cleaned) < MIN_TEXT_LENGTH:
        return None
    return cleaned


def extract_shape_text(data: Any) -> str | None:
    """Extract text from a Sketchpad Live text shape JSON payload, else None."""
    payload = data
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except json.JSONDecodeError:
            return None

    if not isinstance(payload, dict):
        return None

    if payload.get("type") != "text":
        return None

    raw_text = payload.get("text")
    if not isinstance(raw_text, str):
        return None

    cleaned = raw_text.strip()
    if len(cleaned) < MIN_TEXT_LENGTH:
        return None
    return cleaned


def _resolve_room_id(cur: Any, room_id: str) -> str:
    cur.execute(
        'SELECT id FROM "Room" WHERE id = %s OR slug = %s LIMIT 1',
        (room_id, room_id),
    )
    row = cur.fetchone()
    if not row:
        raise RoomNotFoundError(room_id)
    return str(row[0])


def _collect_room_candidates(
    cur: Any,
    canonical_room_id: str,
) -> tuple[list[ChunkCandidate], int, list[str]]:
    cur.execute(
        'SELECT id, message FROM "Chat" WHERE "roomId" = %s ORDER BY id ASC',
        (canonical_room_id,),
    )
    chat_rows = cur.fetchall()

    cur.execute(
        'SELECT id, data FROM "Shape" WHERE "roomId" = %s ORDER BY "createdAt" ASC',
        (canonical_room_id,),
    )
    shape_rows = cur.fetchall()

    candidates: list[ChunkCandidate] = []

    for chat_id, message in chat_rows:
        text = extract_chat_text(message)
        if text is not None:
            candidates.append(
                ChunkCandidate(
                    source_type="chat",
                    source_id=str(chat_id),
                    content=text,
                )
            )

    for shape_id, shape_data in shape_rows:
        text = extract_shape_text(shape_data)
        if text is not None:
            candidates.append(
                ChunkCandidate(
                    source_type="shape_text",
                    source_id=str(shape_id),
                    content=text,
                )
            )

    skipped = (len(chat_rows) + len(shape_rows)) - len(candidates)

    active_board_ids: list[str] = []
    if shape_rows:
        board_description = describe_board([shape_data for _, shape_data in shape_rows])
        board_chunks = split_board_chunks(board_description)
        for idx, chunk_text in enumerate(board_chunks):
            board_source_id = f"{canonical_room_id}:{idx}"
            active_board_ids.append(board_source_id)
            candidates.append(
                ChunkCandidate(
                    source_type="board",
                    source_id=board_source_id,
                    content=chunk_text,
                )
            )

    return candidates, skipped, active_board_ids


def _fetch_existing_chunk_contents(cur: Any, canonical_room_id: str) -> dict[tuple[str, str], str]:
    cur.execute(
        """
        SELECT "sourceType", "sourceId", content
        FROM "KnowledgeChunk"
        WHERE "roomId" = %s AND embedding IS NOT NULL
        """,
        (canonical_room_id,),
    )
    rows = cur.fetchall()
    return {(str(row[0]), str(row[1])): str(row[2]) for row in rows}


def _delete_stale_board_chunks(
    cur: Any,
    canonical_room_id: str,
    active_board_ids: list[str],
) -> None:
    if active_board_ids:
        cur.execute(
            """
            DELETE FROM "KnowledgeChunk"
            WHERE "roomId" = %s
              AND "sourceType" = 'board'
              AND NOT ("sourceId" = ANY(%s))
            """,
            (canonical_room_id, active_board_ids),
        )
    else:
        cur.execute(
            """
            DELETE FROM "KnowledgeChunk"
            WHERE "roomId" = %s
              AND "sourceType" = 'board'
            """,
            (canonical_room_id,),
        )


def index_room(
    room_id: str,
    conn: Any | None = None,
    embed_fn: Callable[[Sequence[str]], list[list[float]]] = embed,
) -> dict[str, int]:
    """Read chat messages, text shapes, and drawn board descriptions, embed changed ones, and upsert."""
    if conn is None:
        with get_connection() as owned_conn:
            return index_room(room_id=room_id, conn=owned_conn, embed_fn=embed_fn)

    with conn.cursor() as cur:
        canonical_room_id = _resolve_room_id(cur, room_id)
        candidates, skipped, active_board_ids = _collect_room_candidates(cur, canonical_room_id)
        _delete_stale_board_chunks(cur, canonical_room_id, active_board_ids)

        if candidates:
            existing_contents = _fetch_existing_chunk_contents(cur, canonical_room_id)
            to_upsert = [
                candidate
                for candidate in candidates
                if existing_contents.get((candidate.source_type, candidate.source_id)) != candidate.content
            ]

            if to_upsert:
                vectors = embed_fn([candidate.content for candidate in to_upsert])
                if len(vectors) != len(to_upsert):
                    raise RuntimeError("Embedding count mismatch")

                upsert_sql = """
                    INSERT INTO "KnowledgeChunk" (
                        id,
                        "roomId",
                        "sourceType",
                        "sourceId",
                        content,
                        embedding,
                        "createdAt"
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, NOW())
                    ON CONFLICT ("sourceType", "sourceId")
                    DO UPDATE SET
                        "roomId" = EXCLUDED."roomId",
                        content = EXCLUDED.content,
                        embedding = EXCLUDED.embedding
                """
                params = [
                    (
                        str(uuid.uuid4()),
                        canonical_room_id,
                        candidate.source_type,
                        candidate.source_id,
                        candidate.content,
                        Vector(vector),
                    )
                    for candidate, vector in zip(to_upsert, vectors, strict=True)
                ]
                cur.executemany(upsert_sql, params)

    conn.commit()

    indexed = len(candidates)
    total = indexed + skipped
    return {
        "indexed": indexed,
        "skipped": skipped,
        "total": total,
    }


def debug_search(
    room_id: str,
    query: str,
    k: int = 5,
    conn: Any | None = None,
    embed_fn: Callable[[Sequence[str]], list[list[float]]] = embed,
) -> dict[str, Any]:
    """Temporary cosine similarity search over KnowledgeChunk rows for a single room."""
    if conn is None:
        with get_connection() as owned_conn:
            return debug_search(room_id=room_id, query=query, k=k, conn=owned_conn, embed_fn=embed_fn)

    query_vector = Vector(embed_fn([query.strip()])[0])

    with conn.cursor() as cur:
        canonical_room_id = _resolve_room_id(cur, room_id)
        cur.execute(
            """
            SELECT
                content,
                "sourceType",
                "sourceId",
                1 - (embedding <=> %s::vector) AS similarity
            FROM "KnowledgeChunk"
            WHERE "roomId" = %s AND embedding IS NOT NULL
            ORDER BY embedding <=> %s::vector
            LIMIT %s
            """,
            (query_vector, canonical_room_id, query_vector, k),
        )
        rows = cur.fetchall()

    return {
        "temporary": True,
        "roomId": canonical_room_id,
        "results": [
            {
                "content": row[0],
                "sourceType": row[1],
                "sourceId": row[2],
                "similarity": float(row[3]),
            }
            for row in rows
        ],
    }
