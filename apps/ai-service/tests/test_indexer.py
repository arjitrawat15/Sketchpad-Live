from __future__ import annotations

import os
from typing import Any

import numpy as np
from fastapi.testclient import TestClient

os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")

from app import embeddings, llm  # noqa: E402
from app.indexer import (  # noqa: E402
    RoomNotFoundError,
    extract_chat_text,
    extract_shape_text,
    index_room,
)
from app.main import app  # noqa: E402


class FakeCursor:
    def __init__(self, state: dict[str, Any]) -> None:
        self.state = state
        self._results: list[tuple[Any, ...]] = []

    def __enter__(self) -> FakeCursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        normalized = " ".join(sql.split())
        if 'DELETE FROM "KnowledgeChunk"' in normalized:
            room_id = params[0]
            if 'NOT ("sourceId" = ANY(%s))' in normalized:
                keep_ids = set(params[1])
                self.state["chunks"] = {
                    k: v
                    for k, v in self.state["chunks"].items()
                    if not (v["roomId"] == room_id and v["sourceType"] == "board" and v["sourceId"] not in keep_ids)
                }
            else:
                self.state["chunks"] = {
                    k: v
                    for k, v in self.state["chunks"].items()
                    if not (v["roomId"] == room_id and v["sourceType"] == "board")
                }
            self._results = []
            return
        if 'FROM "Room"' in normalized:
            target = params[0]
            room = self.state["rooms"].get(target)
            self._results = [(room["id"],)] if room else []
        elif 'FROM "Chat"' in normalized:
            room_id = params[0]
            self._results = [
                (row["id"], row["message"])
                for row in self.state["chats"]
                if row["roomId"] == room_id
            ]
        elif 'FROM "Shape"' in normalized:
            room_id = params[0]
            self._results = [
                (row["id"], row["data"])
                for row in self.state["shapes"]
                if row["roomId"] == room_id
            ]
        elif 'FROM "KnowledgeChunk"' in normalized:
            room_id = params[0]
            self._results = [
                (chunk["sourceType"], chunk["sourceId"], chunk["content"])
                for chunk in self.state["chunks"].values()
                if chunk["roomId"] == room_id and chunk["embedding"] is not None
            ]
        else:
            self._results = []

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._results[0] if self._results else None

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self._results)

    def executemany(self, sql: str, seq_of_params: list[tuple[Any, ...]]) -> None:
        assert 'ON CONFLICT ("sourceType", "sourceId")' in " ".join(sql.split())
        chunks = self.state["chunks"]
        for row_id, room_id, source_type, source_id, content, vector in seq_of_params:
            key = (source_type, source_id)
            if key in chunks:
                # Upsert updates content, roomId, embedding while preserving original row id.
                chunks[key]["roomId"] = room_id
                chunks[key]["content"] = content
                chunks[key]["embedding"] = vector
            else:
                chunks[key] = {
                    "id": row_id,
                    "roomId": room_id,
                    "sourceType": source_type,
                    "sourceId": source_id,
                    "content": content,
                    "embedding": vector,
                }


class FakeConnection:
    def __init__(self, state: dict[str, Any]) -> None:
        self.state = state
        self.committed = False

    def cursor(self) -> FakeCursor:
        return FakeCursor(self.state)

    def commit(self) -> None:
        self.committed = True


def _fake_embed(texts: list[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for idx, _ in enumerate(texts):
        vec = np.zeros(384, dtype=np.float32)
        vec[idx % 384] = 1.0
        vectors.append(vec.tolist())
    return vectors


def test_extract_chat_text_skips_short_and_non_strings() -> None:
    assert extract_chat_text(None) is None
    assert extract_chat_text("  ") is None
    assert extract_chat_text("hi") is None
    assert extract_chat_text("  ok ") is None
    assert extract_chat_text("  abc  ") == "abc"
    assert extract_chat_text("Architecture diagram needs auth flow") == "Architecture diagram needs auth flow"


def test_extract_shape_text_only_extracts_valid_text_shapes() -> None:
    assert extract_shape_text({"id": "s1", "type": "rectangle", "text": "ignored"}) is None
    assert extract_shape_text({"id": "s2", "type": "ellipse", "label": "node"}) is None
    assert extract_shape_text({"id": "s3", "type": "text", "text": "ab"}) is None
    assert extract_shape_text({"id": "s4", "type": "text", "text": "  x  "}) is None
    assert extract_shape_text({"id": "s5", "type": "text", "text": 123}) is None
    assert extract_shape_text('{"type": "text", "text": "  Auth Service  "}') == "Auth Service"
    assert extract_shape_text("{bad json") is None


def test_index_room_counts_and_upsert_idempotency() -> None:
    room_uuid = "11111111-1111-1111-1111-111111111111"
    state: dict[str, Any] = {
        "rooms": {room_uuid: {"id": room_uuid, "slug": "ABCDE"}},
        "chats": [
            {"id": 1, "roomId": room_uuid, "message": "ok"},
            {"id": 2, "roomId": room_uuid, "message": "Use PostgreSQL with pgvector"},
        ],
        "shapes": [
            {"id": "rect_1", "roomId": room_uuid, "data": {"type": "rectangle", "width": 100}},
            {"id": "txt_1", "roomId": room_uuid, "data": {"type": "text", "text": "hi"}},
            {"id": "txt_2", "roomId": room_uuid, "data": {"type": "text", "text": "API Gateway"}},
            {"id": "txt_3", "roomId": room_uuid, "data": {"type": "text", "text": "Redis Cache"}},
        ],
        "chunks": {},
    }
    conn = FakeConnection(state)

    first = index_room(room_uuid, conn=conn, embed_fn=_fake_embed)
    assert conn.committed is True
    # 1 valid chat + 2 valid text shapes + 1 board description chunk = 4 indexed; 3 skipped (short chat, rect, short text)
    assert first == {"indexed": 4, "skipped": 3, "total": 7}
    assert len(state["chunks"]) == 4
    original_ids = {k: v["id"] for k, v in state["chunks"].items()}

    # Update one chat message and re-run: count of chunks must remain 4 (idempotent upsert).
    state["chats"][1]["message"] = "Use PostgreSQL 16 with pgvector HNSW"
    second = index_room(room_uuid, conn=conn, embed_fn=_fake_embed)
    assert second == {"indexed": 4, "skipped": 3, "total": 7}
    assert len(state["chunks"]) == 4
    assert {k: v["id"] for k, v in state["chunks"].items()} == original_ids
    assert state["chunks"][("chat", "2")]["content"] == "Use PostgreSQL 16 with pgvector HNSW"


def test_index_room_skips_reembedding_unchanged_chunks() -> None:
    room_uuid = "22222222-2222-2222-2222-222222222222"
    embed_calls: list[list[str]] = []

    def tracking_embed(texts: list[str]) -> list[list[float]]:
        embed_calls.append(list(texts))
        return _fake_embed(texts)

    state: dict[str, Any] = {
        "rooms": {room_uuid: {"id": room_uuid, "slug": "CHEAP"}},
        "chats": [
            {"id": 10, "roomId": room_uuid, "message": "PostgreSQL stores room shapes"},
        ],
        "shapes": [
            {"id": "txt_10", "roomId": room_uuid, "data": {"type": "text", "text": "WebSocket Server"}},
        ],
        "chunks": {},
    }
    conn = FakeConnection(state)

    first = index_room(room_uuid, conn=conn, embed_fn=tracking_embed)
    assert first == {"indexed": 3, "skipped": 0, "total": 3}
    assert len(embed_calls) == 1
    assert len(embed_calls[0]) == 3

    # Re-run without changes: embed_fn should not be called at all.
    second = index_room(room_uuid, conn=conn, embed_fn=tracking_embed)
    assert second == {"indexed": 3, "skipped": 0, "total": 3}
    assert len(embed_calls) == 1

    # Change one chat message: only the changed item is embedded.
    state["chats"][0]["message"] = "PostgreSQL 16 with pgvector stores room shapes"
    third = index_room(room_uuid, conn=conn, embed_fn=tracking_embed)
    assert third == {"indexed": 3, "skipped": 0, "total": 3}
    assert len(embed_calls) == 2
    assert embed_calls[1] == ["PostgreSQL 16 with pgvector stores room shapes"]


def test_index_room_raises_when_room_missing() -> None:
    conn = FakeConnection({"rooms": {}, "chats": [], "shapes": [], "chunks": {}})
    try:
        index_room("missing-room", conn=conn, embed_fn=_fake_embed)
        raise AssertionError("Expected RoomNotFoundError")
    except RoomNotFoundError:
        pass


def test_health_reports_model_loaded_without_loading_model(monkeypatch) -> None:
    monkeypatch.setattr(embeddings, "_model", None)
    monkeypatch.setattr(llm, "_llm_reachable", None)
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["service"] == "ai-service"
    assert data["model_loaded"] is False
    assert data["llm_reachable"] is None
    assert "redis_ok" in data
    assert "queue_mode" in data
    assert embeddings.is_model_loaded() is False


def test_embed_endpoint_validates_limits(monkeypatch) -> None:
    client = TestClient(app)
    headers = {"X-Internal-Token": "test-internal-key"}

    monkeypatch.setattr("app.routers.ai.embed", _fake_embed)
    ok_res = client.post("/embed", json={"texts": ["hello world"]}, headers=headers)
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["count"] == 1
    assert body["dimensions"] == 384

    too_many = client.post("/embed", json={"texts": ["abc"] * 65}, headers=headers)
    assert too_many.status_code == 422

    too_long = client.post("/embed", json={"texts": ["a" * 2001]}, headers=headers)
    assert too_long.status_code == 422
