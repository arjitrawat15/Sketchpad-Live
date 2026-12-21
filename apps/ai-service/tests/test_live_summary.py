from __future__ import annotations

import asyncio
import os
from typing import Any

import pytest

os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")

from app.live_summary import (  # noqa: E402
    EMPTY_BOARD_SUMMARY,
    clear_live_summary_cache,
    compute_shapes_hash,
    get_live_summary,
)
from app.llm import LLMUnavailable  # noqa: E402
from app.rag import RetrievedChunk, answer_question, build_rag_messages  # noqa: E402
from tests.test_rag import FakeRagConnection, _fake_embed  # noqa: E402


class FakeSummaryCursor:
    def __init__(self, state: dict[str, Any]) -> None:
        self.state = state
        self._results: list[tuple[Any, ...]] = []

    def __enter__(self) -> FakeSummaryCursor:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        normalized = " ".join(sql.split())
        if 'FROM "Room"' in normalized:
            target = params[0]
            room = self.state["rooms"].get(target)
            self._results = [(room["id"],)] if room else []
        elif 'FROM "Shape"' in normalized:
            room_id = params[0]
            self._results = [
                (row["id"], row["data"])
                for row in self.state["shapes"]
                if row["roomId"] == room_id
            ]
        elif 'FROM "Chat"' in normalized:
            room_id = params[0]
            self._results = [
                (row["message"],)
                for row in reversed(self.state["chats"])
                if row["roomId"] == room_id
            ][:5]
        else:
            self._results = []

    def fetchone(self) -> tuple[Any, ...] | None:
        return self._results[0] if self._results else None

    def fetchall(self) -> list[tuple[Any, ...]]:
        return list(self._results)


class FakeSummaryConnection:
    def __init__(self, state: dict[str, Any]) -> None:
        self.state = state

    def cursor(self) -> FakeSummaryCursor:
        return FakeSummaryCursor(self.state)


def test_compute_shapes_hash_changes_on_shape_update() -> None:
    s1 = [("a", {"type": "rectangle", "x": 0, "y": 0, "width": 100, "height": 50, "label": "Client"})]
    s2 = [("a", {"type": "rectangle", "x": 0, "y": 0, "width": 100, "height": 50, "label": "Client"})]
    s3 = [("a", {"type": "rectangle", "x": 0, "y": 0, "width": 100, "height": 50, "label": "Server"})]

    assert compute_shapes_hash(s1) == compute_shapes_hash(s2)
    assert compute_shapes_hash(s1) != compute_shapes_hash(s3)


@pytest.mark.anyio
async def test_live_summary_empty_board() -> None:
    clear_live_summary_cache()
    room_id = "room-empty"
    conn = FakeSummaryConnection(
        {"rooms": {room_id: {"id": room_id}}, "shapes": [], "chats": []}
    )

    llm_calls = 0

    async def fake_chat(*_args, **_kwargs) -> str:
        nonlocal llm_calls
        llm_calls += 1
        return "unused"

    result = await get_live_summary(room_id, conn=conn, chat_fn=fake_chat)
    assert result["summary"] == EMPTY_BOARD_SUMMARY
    assert result["status"] == "ready"
    assert llm_calls == 0


@pytest.mark.anyio
async def test_live_summary_cache_reuse_single_polish_and_hash_change() -> None:
    clear_live_summary_cache()
    room_id = "room-1"
    state: dict[str, Any] = {
        "rooms": {room_id: {"id": room_id}},
        "shapes": [
            {
                "id": "r1",
                "roomId": room_id,
                "data": {"id": "r1", "type": "rectangle", "x": 0, "y": 0, "width": 120, "height": 60, "label": "Client"},
            },
            {
                "id": "r2",
                "roomId": room_id,
                "data": {"id": "r2", "type": "rectangle", "x": 300, "y": 0, "width": 120, "height": 60, "label": "Server"},
            },
            {
                "id": "a1",
                "roomId": room_id,
                "data": {
                    "id": "a1",
                    "type": "arrow",
                    "x": 120,
                    "y": 30,
                    "points": [{"x": 120, "y": 30}, {"x": 300, "y": 30}],
                },
            },
        ],
        "chats": [],
    }
    conn = FakeSummaryConnection(state)
    polish_gate = asyncio.Event()
    llm_calls = 0

    async def slow_chat(*_args, **_kwargs) -> str:
        nonlocal llm_calls
        llm_calls += 1
        await polish_gate.wait()
        return "Client connects to Server via an arrow. This looks like a client-server architecture."

    clock = 100.0

    # First call: returns basic immediately with status "updating" and spawns one polish task.
    res1 = await get_live_summary(room_id, conn=conn, chat_fn=slow_chat, now_fn=lambda: clock)
    assert res1["status"] == "updating"
    assert "Client" in res1["summary"]
    assert "Server" in res1["summary"]

    # Second call while still polishing: must reuse cache and NOT spawn a second polish task.
    res2 = await get_live_summary(room_id, conn=conn, chat_fn=slow_chat, now_fn=lambda: clock + 2.0)
    assert res2["status"] == "updating"
    await asyncio.sleep(0)
    assert llm_calls == 1

    # Complete background polish; subsequent call returns polished with status "ready" and no new LLM call.
    polish_gate.set()
    await asyncio.sleep(0.02)
    res3 = await get_live_summary(room_id, conn=conn, chat_fn=slow_chat, now_fn=lambda: clock + 5.0)
    assert res3["status"] == "ready"
    assert "client-server architecture" in res3["summary"]
    assert llm_calls == 1

    # Unchanged hash 60 seconds later still reuses cache with zero extra LLM calls.
    res4 = await get_live_summary(room_id, conn=conn, chat_fn=slow_chat, now_fn=lambda: clock + 60.0)
    assert res4["status"] == "ready"
    assert llm_calls == 1

    # Modify board after > 20s cooldown: hash changes -> returns new basic with "updating" and polishes again.
    state["shapes"].append(
        {
            "id": "r3",
            "roomId": room_id,
            "data": {"id": "r3", "type": "rectangle", "x": 600, "y": 0, "width": 120, "height": 60, "label": "Database"},
        }
    )
    res5 = await get_live_summary(room_id, conn=conn, chat_fn=slow_chat, now_fn=lambda: clock + 30.0)
    assert res5["status"] == "updating"
    assert "Database" in res5["summary"]
    await asyncio.sleep(0.02)
    assert llm_calls == 2


@pytest.mark.anyio
async def test_live_summary_ollama_down_falls_back_to_basic_only() -> None:
    clear_live_summary_cache()
    room_id = "room-down"
    state = {
        "rooms": {room_id: {"id": room_id}},
        "shapes": [
            {
                "id": "r1",
                "roomId": room_id,
                "data": {"id": "r1", "type": "rectangle", "x": 0, "y": 0, "width": 120, "height": 60, "label": "Auth"},
            }
        ],
        "chats": [],
    }
    conn = FakeSummaryConnection(state)

    async def failing_chat(*_args, **_kwargs) -> str:
        raise LLMUnavailable("Ollama is down")

    first = await get_live_summary(room_id, conn=conn, chat_fn=failing_chat, now_fn=lambda: 500.0)
    assert first["status"] == "updating"
    assert "Auth" in first["summary"]

    await asyncio.sleep(0.02)
    second = await get_live_summary(room_id, conn=conn, chat_fn=failing_chat, now_fn=lambda: 502.0)
    assert second["status"] == "basic_only"
    assert "Auth" in second["summary"]


def test_build_rag_messages_prepends_live_summary_chunk_zero() -> None:
    chunks = [
        RetrievedChunk("c1", "r1", "board", "r1:0", "Rectangle 'Client' and Rectangle 'Server'.", 0.7),
    ]
    messages = build_rag_messages(
        chunks,
        "What is drawn on the board?",
        live_summary="Client connects to Server.",
    )
    user_msg = messages[1]["content"]
    assert "[0] (live summary) Client connects to Server." in user_msg
    assert "[1] (board) Rectangle 'Client' and Rectangle 'Server'." in user_msg


@pytest.mark.anyio
async def test_answer_question_includes_board_chunks_for_summary_question_below_threshold() -> None:
    clear_live_summary_cache()
    room_id = "11111111-1111-1111-1111-111111111111"
    state = {
        "rooms": {room_id: {"id": room_id, "slug": "BOARD1"}},
        "shapes": [
            {
                "id": "r1",
                "roomId": room_id,
                "data": {"id": "r1", "type": "rectangle", "x": 0, "y": 0, "width": 120, "height": 60, "label": "Client"},
            }
        ],
        "chunks": [
            {
                "id": "b0",
                "roomId": room_id,
                "sourceType": "board",
                "sourceId": f"{room_id}:0",
                "content": "The board contains 1 rectangle. Rectangle 'Client' in the center area.",
                "similarity": 0.05,  # Below RAG_MIN_SIMILARITY=0.25, must still be included!
            }
        ],
        "interactions": [],
    }
    conn = FakeRagConnection(state)
    captured_messages: list[list[dict[str, str]]] = []

    async def fake_chat(messages: list[dict[str, str]]) -> str:
        captured_messages.append(messages)
        return "The board shows a Client rectangle [1]."

    res = await answer_question(
        room_id,
        "user-1",
        "What is drawn on the board?",
        conn=conn,
        embed_fn=_fake_embed,
        chat_fn=fake_chat,
    )

    assert len(captured_messages) == 1
    assert "[0] (live summary)" in captured_messages[0][1]["content"]
    assert "[1] (board)" in captured_messages[0][1]["content"]
    assert res["sources"][0]["sourceType"] == "board"
