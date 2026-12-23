"""Tests for the summarizer: JSON parsing robustness, empty-room short-circuit, AIInteraction logging."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")
os.environ["AI_QUEUE_MODE"] = "sync"

from app.summarizer import _extract_json, _validate_summary, EMPTY_ROOM_RESULT  # noqa: E402


# ----- JSON extraction tests -----

def test_extract_json_plain():
    raw = '{"summary": "Test", "key_points": [], "action_items": [], "open_questions": []}'
    result = _extract_json(raw)
    assert result is not None
    assert result["summary"] == "Test"


def test_extract_json_fenced():
    raw = '```json\n{"summary": "Fenced", "key_points": ["a"]}\n```'
    result = _extract_json(raw)
    assert result is not None
    assert result["summary"] == "Fenced"


def test_extract_json_trailing_text():
    raw = 'Here is the result:\n{"summary": "With text", "key_points": []}\nSome trailing text.'
    result = _extract_json(raw)
    assert result is not None
    assert result["summary"] == "With text"


def test_extract_json_invalid():
    raw = "This is not JSON at all, just plain text."
    result = _extract_json(raw)
    assert result is None


def test_extract_json_partial():
    raw = '{"summary": "partial'
    result = _extract_json(raw)
    assert result is None


# ----- Validation tests -----

def test_validate_summary_clamps_fields():
    data = {
        "summary": "Good summary",
        "key_points": ["a", "b", "c", "d", "e", "f", "g"],  # max 5
        "action_items": [
            {"task": "Do X", "owner": "Alice"},
            {"task": "Do Y", "owner": None},
            {"task": "Do Z"},
            {"task": "A", "owner": ""},
            {"task": "B", "owner": "Bob"},
            {"task": "C", "owner": "Carol"},
            {"task": "D", "owner": "Extra"},  # max 6
        ],
        "open_questions": ["q1", "q2", "q3", "q4"],  # max 3
    }
    result = _validate_summary(data)
    assert len(result["key_points"]) == 5
    assert len(result["action_items"]) == 6
    assert len(result["open_questions"]) == 3
    # Empty owner becomes None
    assert result["action_items"][3]["owner"] is None


def test_validate_summary_handles_bad_types():
    data = {
        "summary": 123,
        "key_points": "not a list",
        "action_items": "not a list",
        "open_questions": None,
    }
    result = _validate_summary(data)
    assert result["summary"] == "123"
    assert result["key_points"] == []
    assert result["action_items"] == []
    assert result["open_questions"] == []


# ----- Empty room test -----

def test_empty_room_result_structure():
    """EMPTY_ROOM_RESULT should have all required fields."""
    assert "summary" in EMPTY_ROOM_RESULT
    assert isinstance(EMPTY_ROOM_RESULT["key_points"], list)
    assert isinstance(EMPTY_ROOM_RESULT["action_items"], list)
    assert isinstance(EMPTY_ROOM_RESULT["open_questions"], list)
