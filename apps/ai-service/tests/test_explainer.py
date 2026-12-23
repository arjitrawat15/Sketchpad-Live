"""Tests for the explainer: shape loading and selection filtering."""

from __future__ import annotations

import json
import os
from unittest.mock import MagicMock, patch

import pytest

os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")
os.environ["AI_QUEUE_MODE"] = "sync"

from app.explainer import _load_selected_shapes, explain_shapes  # noqa: E402


# ----- _load_selected_shapes tests -----

def _mock_cursor(rows: list[tuple]):
    """Create a mock cursor that returns given rows."""
    cur = MagicMock()
    cur.fetchall.return_value = rows
    cur.__enter__ = MagicMock(return_value=cur)
    cur.__exit__ = MagicMock(return_value=False)
    return cur


def _mock_conn(cur):
    conn = MagicMock()
    conn.cursor.return_value = cur
    conn.__enter__ = MagicMock(return_value=conn)
    conn.__exit__ = MagicMock(return_value=False)
    return conn


@patch("app.explainer._resolve_room_id", return_value="room-canonical")
@patch("app.explainer.get_connection")
def test_load_shapes_returns_dicts(mock_get_conn, mock_resolve):
    shape1 = {"id": "s1", "type": "rectangle", "x": 10, "y": 20}
    shape2 = {"id": "s2", "type": "ellipse", "x": 30, "y": 40}
    cur = _mock_cursor([(shape1,), (shape2,)])
    mock_get_conn.return_value = _mock_conn(cur)

    result = _load_selected_shapes("room-1", ["s1", "s2"])
    assert len(result) == 2
    assert result[0]["id"] == "s1"
    assert result[1]["id"] == "s2"


@patch("app.explainer._resolve_room_id", return_value="room-canonical")
@patch("app.explainer.get_connection")
def test_load_shapes_parses_json_strings(mock_get_conn, mock_resolve):
    shape_json = json.dumps({"id": "s1", "type": "text", "content": "hello"})
    cur = _mock_cursor([(shape_json,)])
    mock_get_conn.return_value = _mock_conn(cur)

    result = _load_selected_shapes("room-1", ["s1"])
    assert len(result) == 1
    assert result[0]["type"] == "text"


@patch("app.explainer._resolve_room_id", return_value="room-canonical")
@patch("app.explainer.get_connection")
def test_load_shapes_skips_invalid_json(mock_get_conn, mock_resolve):
    cur = _mock_cursor([("not valid json",)])
    mock_get_conn.return_value = _mock_conn(cur)

    result = _load_selected_shapes("room-1", ["s1"])
    assert len(result) == 0


@patch("app.explainer._resolve_room_id", return_value="room-canonical")
@patch("app.explainer.get_connection")
def test_load_shapes_empty_selection(mock_get_conn, mock_resolve):
    result = _load_selected_shapes("room-1", [])
    assert result == []


# ----- explain_shapes tests -----

@pytest.mark.anyio
async def test_explain_shapes_missing_fields():
    with pytest.raises(ValueError, match="roomId and selection are required"):
        await explain_shapes({"roomId": "", "selection": []})


@pytest.mark.anyio
@patch("app.explainer.log_ai_interaction")
@patch("app.explainer.chat_completion", return_value="This shows two rectangles connected by an arrow.")
@patch("app.explainer.describe_board", return_value="Two rectangles with an arrow between them.")
@patch("app.explainer._load_selected_shapes")
async def test_explain_shapes_success(mock_load, mock_describe, mock_llm, mock_log):
    mock_load.return_value = [
        {"id": "s1", "type": "rectangle"},
        {"id": "s2", "type": "arrow"},
    ]

    result = await explain_shapes({
        "roomId": "room-1",
        "selection": ["s1", "s2"],
        "userId": "user-1",
    })

    assert "explanation" in result
    assert result["explanation"] == "This shows two rectangles connected by an arrow."
    mock_llm.assert_called_once()


@pytest.mark.anyio
@patch("app.explainer._load_selected_shapes")
async def test_explain_shapes_no_shapes_found(mock_load):
    mock_load.return_value = []

    result = await explain_shapes({
        "roomId": "room-1",
        "selection": ["nonexistent"],
        "userId": "user-1",
    })

    assert result["explanation"] == "No shapes found for the given selection."
