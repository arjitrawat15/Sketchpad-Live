from __future__ import annotations

import os
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")

from app.llm import LLMTimeout, LLMUnavailable  # noqa: E402
from app.main import app  # noqa: E402
from app.rag import (  # noqa: E402
    MAX_CHUNK_CHARS,
    NO_CONTEXT_ANSWER,
    RAG_SYSTEM_PROMPT,
    RetrievedChunk,
    answer_question,
    build_rag_messages,
    search_rooms,
    select_sources,
)


class FakeRagCursor:
    def __init__(self, state: dict[str, Any]) -> None:
        self.state = state
        self._results: list[tuple[Any, ...]] = []

    def __enter__(self) -> FakeRagCursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        normalized = " ".join(sql.split())
        if 'INSERT INTO "AIInteraction"' in normalized:
            if self.state.get("fail_interaction_log"):
                raise RuntimeError("Simulated DB logging error")
            self.state["interactions"].append(params)
            self._results = []
            return

        if 'DELETE FROM "KnowledgeChunk"' in normalized:
            self._results = []
            return
        if 'FROM "Room"' in normalized:
            target = params[0]
            room = self.state["rooms"].get(target)
            self._results = [(room["id"],)] if room else []
        elif 'FROM "Chat"' in normalized:
            self._results = []
        elif 'FROM "Shape"' in normalized:
            room_id = params[0]
            self._results = [
                (row["id"], row["data"])
                for row in self.state.get("shapes", [])
                if row["roomId"] == room_id
            ]
        elif 'FROM "KnowledgeChunk"' in normalized and '"sourceType" = \'board\'' in normalized:
            room_id = params[1]
            matches = [
                (
                    chunk["id"],
                    chunk["roomId"],
                    chunk["sourceType"],
                    chunk["sourceId"],
                    chunk["content"],
                    chunk["similarity"],
                )
                for chunk in self.state["chunks"]
                if chunk["roomId"] == room_id and chunk["sourceType"] == "board"
            ]
            matches.sort(key=lambda item: item[3])
            self._results = matches
        elif 'FROM "KnowledgeChunk"' in normalized and 'WHERE "roomId" = ANY(%s)' in normalized:
            allowed_room_ids = set(params[1])
            min_sim = float(params[3])
            k = int(params[5])
            matches = [
                (
                    chunk["id"],
                    chunk["roomId"],
                    chunk["sourceType"],
                    chunk["sourceId"],
                    chunk["content"],
                    chunk["similarity"],
                )
                for chunk in self.state["chunks"]
                if chunk["roomId"] in allowed_room_ids and chunk["similarity"] >= min_sim
            ]
            matches.sort(key=lambda item: item[5], reverse=True)
            self._results = matches[:k]
        elif 'FROM "KnowledgeChunk"' in normalized and 'WHERE "roomId" = %s AND embedding IS NOT NULL ORDER BY' in normalized:
            room_id = params[1]
            top_k = int(params[3])
            matches = [
                (
                    chunk["id"],
                    chunk["roomId"],
                    chunk["sourceType"],
                    chunk["sourceId"],
                    chunk["content"],
                    chunk["similarity"],
                )
                for chunk in self.state["chunks"]
                if chunk["roomId"] == room_id
            ]
            matches.sort(key=lambda item: item[5], reverse=True)
            self._results = matches[:top_k]
        elif 'FROM "KnowledgeChunk"' in normalized:
            room_id = params[0]
            self._results = [
                (chunk["sourceType"], chunk["sourceId"], chunk["content"])
                for chunk in self.state["chunks"]
                if chunk["roomId"] == room_id
            ]
        else:
            self._results = []

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._results[0] if self._results else None

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self._results)

    def executemany(self, _sql: str, _seq: list[tuple[Any, ...]]) -> None:
        return None


class FakeRagConnection:
    def __init__(self, state: dict[str, Any]) -> None:
        self.state = state

    def cursor(self) -> FakeRagCursor:
        return FakeRagCursor(self.state)

    def commit(self) -> None:
        return None


def _fake_embed(texts: list[str]) -> list[list[float]]:
    vec = np.zeros(384, dtype=np.float32)
    vec[0] = 1.0
    return [vec.tolist() for _ in texts]


def test_build_rag_messages_truncates_chunks() -> None:
    long_text = "PostgreSQL " + ("x" * 600)
    chunks = [
        RetrievedChunk(
            id="c1",
            room_id="r1",
            source_type="chat",
            source_id="1",
            content=long_text,
            similarity=0.82,
        ),
        RetrievedChunk(
            id="c2",
            room_id="r1",
            source_type="shape_text",
            source_id="s1",
            content="Auth uses JWT",
            similarity=0.61,
        ),
    ]

    messages = build_rag_messages(chunks, "Which database do we use?")
    assert messages[0] == {"role": "system", "content": RAG_SYSTEM_PROMPT}
    user_msg = messages[1]["content"]
    assert "[1] (chat) " in user_msg
    assert "[2] (shape_text) Auth uses JWT" in user_msg
    assert "Question: Which database do we use?" in user_msg

    first_line = user_msg.splitlines()[1]
    snippet_part = first_line.split("[1] (chat) ", 1)[1]
    assert len(snippet_part) <= MAX_CHUNK_CHARS
    assert snippet_part.endswith("...")


def test_select_sources_filters_to_cited_or_returns_all() -> None:
    chunks = [
        RetrievedChunk("c1", "r1", "chat", "1", "First chunk", 0.9),
        RetrievedChunk("c2", "r1", "shape_text", "s2", "Second chunk", 0.7),
    ]

    cited_only = select_sources(chunks, "We use Postgres [2].")
    assert len(cited_only) == 1
    assert cited_only[0]["n"] == 2
    assert cited_only[0]["sourceId"] == "s2"

    uncited_all = select_sources(chunks, "We use Postgres.")
    assert len(uncited_all) == 2


@pytest.mark.anyio
async def test_answer_question_short_circuits_below_similarity_threshold() -> None:
    room_id = "11111111-1111-1111-1111-111111111111"
    state = {
        "rooms": {room_id: {"id": room_id, "slug": "ROOM1"}},
        "chunks": [
            {
                "id": "c1",
                "roomId": room_id,
                "sourceType": "chat",
                "sourceId": "1",
                "content": "Database is PostgreSQL",
                "similarity": 0.12,
            }
        ],
        "interactions": [],
    }
    conn = FakeRagConnection(state)
    llm_called = False

    async def fake_chat(_messages: list[dict[str, str]]) -> str:
        nonlocal llm_called
        llm_called = True
        return "Should not happen"

    result = await answer_question(
        room_id,
        "user-1",
        "What is the capital of France?",
        conn=conn,
        embed_fn=_fake_embed,
        chat_fn=fake_chat,
    )

    assert llm_called is False
    assert result["answer"] == NO_CONTEXT_ANSWER
    assert result["sources"] == []
    assert result["interactionId"] is not None
    assert len(state["interactions"]) == 1


@pytest.mark.anyio
async def test_answer_question_survives_interaction_logging_failure() -> None:
    room_id = "11111111-1111-1111-1111-111111111111"
    state = {
        "rooms": {room_id: {"id": room_id, "slug": "ROOM1"}},
        "chunks": [
            {
                "id": "c1",
                "roomId": room_id,
                "sourceType": "chat",
                "sourceId": "1",
                "content": "Our primary database is PostgreSQL 16.",
                "similarity": 0.88,
            }
        ],
        "interactions": [],
        "fail_interaction_log": True,
    }
    conn = FakeRagConnection(state)

    async def fake_chat(_messages: list[dict[str, str]]) -> str:
        return "We use PostgreSQL 16 [1]."

    result = await answer_question(
        room_id,
        "user-1",
        "Which database do we use?",
        conn=conn,
        embed_fn=_fake_embed,
        chat_fn=fake_chat,
    )

    assert result["answer"] == "We use PostgreSQL 16 [1]."
    assert len(result["sources"]) == 1
    assert result["sources"][0]["sourceId"] == "1"
    assert result["interactionId"] is None


def test_ask_endpoint_returns_503_on_ollama_connection_error(monkeypatch) -> None:
    async def mock_prepare(*_args, **_kwargs):
        raise LLMUnavailable("Connection refused")

    async def mock_answer(*_args, **_kwargs):
        raise LLMUnavailable("Connection refused")

    monkeypatch.setattr("app.routers.ai.answer_question", mock_answer)

    client = TestClient(app)
    res = client.post(
        "/ask",
        json={"roomId": "room-1", "question": "Which database?"},
        headers={"X-Internal-Token": "test-internal-key", "X-User-Id": "u1"},
    )
    assert res.status_code == 503
    assert res.json() == {"detail": "LLM unavailable. Is Ollama running?"}


def test_ask_endpoint_returns_504_on_ollama_timeout(monkeypatch) -> None:
    async def mock_answer(*_args, **_kwargs):
        raise LLMTimeout("Timed out")

    monkeypatch.setattr("app.routers.ai.answer_question", mock_answer)

    client = TestClient(app)
    res = client.post(
        "/ask",
        json={"roomId": "room-1", "question": "Which database?"},
        headers={"X-Internal-Token": "test-internal-key", "X-User-Id": "u1"},
    )
    assert res.status_code == 504


@pytest.mark.anyio
async def test_llm_chat_completion_maps_connect_error_to_llm_unavailable(monkeypatch) -> None:
    from app.llm import chat_completion

    class FailingAsyncClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args) -> None:
            return None

        async def post(self, *args, **kwargs):
            raise httpx.ConnectError("Connection refused")

    monkeypatch.setattr(httpx, "AsyncClient", FailingAsyncClient)

    with pytest.raises(LLMUnavailable):
        await chat_completion([{"role": "user", "content": "hi"}])


def test_search_rooms_groups_filters_and_restricts_to_allowed_rooms() -> None:
    state = {
        "chunks": [
            {
                "id": "c1",
                "roomId": "r-auth",
                "sourceType": "chat",
                "sourceId": "1",
                "content": "JWT authentication uses HS256",
                "similarity": 0.91,
            },
            {
                "id": "c2",
                "roomId": "r-auth",
                "sourceType": "shape_text",
                "sourceId": "s2",
                "content": "Bearer auth middleware",
                "similarity": 0.72,
            },
            {
                "id": "c3",
                "roomId": "r-other",
                "sourceType": "chat",
                "sourceId": "2",
                "content": "Secret room auth note",
                "similarity": 0.99,
            },
            {
                "id": "c4",
                "roomId": "r-low",
                "sourceType": "chat",
                "sourceId": "3",
                "content": "Unrelated low similarity",
                "similarity": 0.1,
            },
        ],
        "interactions": [],
    }
    conn = FakeRagConnection(state)

    results = search_rooms(
        "authentication",
        ["r-auth", "r-low"],
        k=8,
        user_id="user-1",
        conn=conn,
        embed_fn=_fake_embed,
    )

    assert len(results) == 1
    assert results[0]["roomId"] == "r-auth"
    assert results[0]["bestSimilarity"] == 0.91
    assert len(results[0]["hits"]) == 2
    assert len(state["interactions"]) == 1
    assert state["interactions"][0][3] == "search"
