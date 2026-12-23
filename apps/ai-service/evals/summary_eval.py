"""Evaluation for summarizer: JSON extraction robustness, validation, empty-room handling.

Tests the deterministic parts without LLM calls.
"""

from __future__ import annotations

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("INTERNAL_API_KEY", "eval-key")
os.environ["AI_QUEUE_MODE"] = "sync"

from app.summarizer import _extract_json, _validate_summary, EMPTY_ROOM_RESULT


JSON_EXTRACTION_CASES = [
    ("plain_json", '{"summary": "hello", "key_points": ["a"]}', True),
    ("fenced_json", '```json\n{"summary": "hello"}\n```', True),
    ("fenced_no_lang", '```\n{"summary": "hi"}\n```', True),
    ("trailing_text", '{"summary": "hi"}\n\nHope that helps!', True),
    ("leading_text", 'Here is the result:\n{"summary": "test"}', True),
    ("completely_invalid", "this is just plain text with no json", False),
    ("empty_string", "", False),
    ("nested_braces", '{"summary": "has {braces}", "key_points": []}', True),
]

VALIDATION_CASES = [
    ("normal", {"summary": "A good summary", "key_points": ["p1", "p2"], "action_items": [{"task": "a1"}], "open_questions": ["q1"]},
     lambda v: len(v["key_points"]) == 2 and len(v["action_items"]) == 1),
    ("clamp_key_points", {"summary": "s", "key_points": ["p1", "p2", "p3", "p4", "p5", "p6", "p7"]},
     lambda v: len(v["key_points"]) <= 5),
    ("clamp_action_items", {"summary": "s", "action_items": [{"task": f"a{i}"} for i in range(10)]},
     lambda v: len(v["action_items"]) <= 6),
    ("clamp_open_questions", {"summary": "s", "open_questions": ["q"] * 8},
     lambda v: len(v["open_questions"]) <= 3),
    ("missing_fields_filled", {"summary": "just a summary"},
     lambda v: "key_points" in v and "action_items" in v and "open_questions" in v),
    ("non_list_key_points", {"summary": "s", "key_points": "not a list"},
     lambda v: isinstance(v["key_points"], list)),
    ("non_string_summary", {"summary": 123},
     lambda v: isinstance(v["summary"], str)),
]


def run() -> dict[str, object]:
    results = {"passed": 0, "failed": 0, "total": 0, "details": []}

    def check(name, condition):
        results["total"] += 1
        ok = bool(condition)
        if ok:
            results["passed"] += 1
        else:
            results["failed"] += 1
        results["details"].append({"name": name, "pass": ok})

    # JSON extraction
    for name, raw, should_parse in JSON_EXTRACTION_CASES:
        parsed = _extract_json(raw)
        if should_parse:
            check(f"extract_{name}", parsed is not None and isinstance(parsed, dict))
        else:
            check(f"extract_{name}", parsed is None)

    # Validation
    for name, data, validator in VALIDATION_CASES:
        validated = _validate_summary(data)
        check(f"validate_{name}", validator(validated))

    # Empty room result structure
    check("empty_room_has_summary", "summary" in EMPTY_ROOM_RESULT)
    check("empty_room_has_key_points", isinstance(EMPTY_ROOM_RESULT.get("key_points"), list))
    check("empty_room_has_action_items", isinstance(EMPTY_ROOM_RESULT.get("action_items"), list))

    return results


if __name__ == "__main__":
    res = run()
    print(f"\nSummary Eval: {res['passed']}/{res['total']} passed")
    for d in res["details"]:
        status = "PASS" if d["pass"] else "FAIL"
        print(f"  [{status}] {d['name']}")
    sys.exit(0 if res["failed"] == 0 else 1)
