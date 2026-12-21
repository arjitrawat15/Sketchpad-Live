from __future__ import annotations

import os
from typing import Any

import numpy as np

os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")

from app.board_describer import describe_board, split_board_chunks, summarize_board_basic  # noqa: E402
from app.indexer import index_room  # noqa: E402
from tests.test_indexer import FakeConnection, _fake_embed  # noqa: E402


def test_describe_board_empty() -> None:
    assert describe_board([]) == "The board is empty."
    assert summarize_board_basic([]) == "The board is empty."
    assert split_board_chunks("The board is empty.") == []


def test_describe_board_counts_labels_arrow_and_freehand() -> None:
    shapes = [
        {"id": "r1", "type": "rectangle", "x": 40, "y": 100, "width": 160, "height": 90, "label": "Client"},
        {"id": "r2", "type": "rectangle", "x": 420, "y": 100, "width": 160, "height": 90, "label": "Server"},
        {
            "id": "a1",
            "type": "arrow",
            "x": 200,
            "y": 145,
            "points": [{"x": 200, "y": 145}, {"x": 420, "y": 145}],
            "endArrowhead": "arrow",
        },
        {
            "id": "p1",
            "type": "pencil",
            "x": 50,
            "y": 360,
            "points": [{"x": 50, "y": 360}, {"x": 120, "y": 390}],
        },
    ]

    desc = describe_board(shapes)
    assert "2 rectangles" in desc
    assert "1 arrow" in desc
    assert "1 freehand drawing" in desc
    assert "Client" in desc
    assert "Server" in desc
    assert "Arrow from 'Client' to 'Server'." in desc
    assert "Freehand drawing near bottom-left." in desc

    basic = summarize_board_basic(shapes)
    assert "Client" in basic
    assert "Server" in basic
    assert "Arrow from 'Client' to 'Server'." in basic


def test_describe_board_detects_containment_and_ellipse_diamond() -> None:
    shapes = [
        {"id": "outer", "type": "rectangle", "x": 50, "y": 50, "width": 400, "height": 260, "label": "VPC"},
        {"id": "inner_ellipse", "type": "ellipse", "x": 180, "y": 160, "radiusX": 50, "radiusY": 35, "label": "API"},
        {"id": "d1", "type": "diamond", "x": 550, "y": 120, "width": 120, "height": 90},
    ]

    desc = describe_board(shapes)
    assert "1 rectangle" in desc
    assert "1 ellipse" in desc
    assert "1 diamond" in desc
    assert "'API' is inside 'VPC'." in desc
    assert "Unlabeled diamond" in desc


def test_split_board_chunks_respects_sentence_boundaries() -> None:
    sentences = [f"Sentence {idx} describes shape {idx} positioned cleanly on the whiteboard." for idx in range(12)]
    description = " ".join(sentences)
    chunks = split_board_chunks(description, max_chars=200)

    assert len(chunks) > 1
    assert all(len(chunk) <= 200 for chunk in chunks)
    assert all(chunk.endswith(".") for chunk in chunks)


def test_index_room_deletes_stale_board_chunks_when_board_shrinks_or_empties() -> None:
    room_uuid = "33333333-3333-3333-3333-333333333333"
    # Build many shapes so description produces >= 2 board chunks initially.
    many_shapes = [
        {
            "id": f"rect_{i}",
            "roomId": room_uuid,
            "data": {
                "type": "rectangle",
                "x": (i % 4) * 220,
                "y": (i // 4) * 160,
                "width": 160,
                "height": 90,
                "label": f"Microservice Component Number {i}",
            },
        }
        for i in range(16)
    ]

    state: dict[str, Any] = {
        "rooms": {room_uuid: {"id": room_uuid, "slug": "SHRINK"}},
        "chats": [],
        "shapes": many_shapes,
        "chunks": {},
    }
    conn = FakeConnection(state)

    res1 = index_room(room_uuid, conn=conn, embed_fn=_fake_embed)
    board_keys_1 = [k for k in state["chunks"] if k[0] == "board"]
    assert len(board_keys_1) >= 2
    assert res1["indexed"] == len(board_keys_1)

    # Shrink board to 1 small shape -> stale board chunks (:1, :2, ...) must be deleted.
    state["shapes"] = [many_shapes[0]]
    res2 = index_room(room_uuid, conn=conn, embed_fn=_fake_embed)
    board_keys_2 = [k for k in state["chunks"] if k[0] == "board"]
    assert len(board_keys_2) == 1
    assert board_keys_2 == [("board", f"{room_uuid}:0")]
    assert res2["indexed"] == 1

    # Remove all shapes -> zero board chunks remain.
    state["shapes"] = []
    res3 = index_room(room_uuid, conn=conn, embed_fn=_fake_embed)
    board_keys_3 = [k for k in state["chunks"] if k[0] == "board"]
    assert board_keys_3 == []
    assert res3 == {"indexed": 0, "skipped": 0, "total": 0}
