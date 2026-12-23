"""Evaluation for board_describer: deterministic description quality.

Checks:
- Empty board returns "The board is empty."
- Shape counts are accurate
- Labeled shapes are mentioned by name
- Containment is detected
- Connections reference correct shapes
- Output stays within MAX_DESCRIPTION_CHARS
"""

from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("INTERNAL_API_KEY", "eval-key")
os.environ["AI_QUEUE_MODE"] = "sync"

from app.board_describer import describe_board, summarize_board_basic, split_board_chunks, MAX_DESCRIPTION_CHARS


def _rect(id, x, y, w, h, label=""):
    s = {"id": id, "type": "rectangle", "x": x, "y": y, "width": w, "height": h}
    if label:
        s["label"] = label
    return s


def _ellipse(id, cx, cy, rx, ry, label=""):
    s = {"id": id, "type": "ellipse", "x": cx, "y": cy, "radiusX": rx, "radiusY": ry}
    if label:
        s["label"] = label
    return s


def _arrow(id, pts, label=""):
    s = {"id": id, "type": "arrow", "x": pts[0]["x"], "y": pts[0]["y"], "points": pts}
    if label:
        s["label"] = label
    return s


def _text(id, x, y, text):
    return {"id": id, "type": "text", "x": x, "y": y, "text": text, "fontSize": 16}


CASES = []


def _add(name, shapes, checks):
    CASES.append((name, shapes, checks))


# 1. Empty board
_add("empty_board", [], [
    lambda d: d == "The board is empty.",
])

# 2. Single rectangle
_add("single_rect", [_rect("r1", 100, 100, 200, 100, "Login")], [
    lambda d: "1 rectangle" in d,
    lambda d: "Login" in d,
])

# 3. Multiple shapes with counts
_add("multi_shapes", [
    _rect("r1", 0, 0, 100, 50),
    _rect("r2", 200, 0, 100, 50),
    _ellipse("e1", 150, 200, 40, 40),
], [
    lambda d: "2 rectangles" in d,
    lambda d: "1 ellipse" in d,
])

# 4. Containment: text inside a rectangle
_add("containment_text_in_rect", [
    _rect("r1", 50, 50, 300, 200),
    _text("t1", 100, 120, "Database"),
], [
    lambda d: "Database" in d,
    lambda d: "inside" in d.lower(),
])

# 5. Arrow connecting two labeled shapes
_add("arrow_connection", [
    _rect("r1", 0, 100, 150, 80, "Start"),
    _rect("r2", 300, 100, 150, 80, "End"),
    _arrow("a1", [{"x": 150, "y": 140}, {"x": 300, "y": 140}]),
], [
    lambda d: "Start" in d,
    lambda d: "End" in d,
    lambda d: "Arrow" in d or "arrow" in d,
])

# 6. Output length within limits
_add("length_cap", [
    _rect(f"r{i}", i * 50, i * 50, 100, 60, f"Box{i}") for i in range(20)
], [
    lambda d: len(d) <= MAX_DESCRIPTION_CHARS,
    lambda d: "20 rectangles" in d,
])

# 7. summarize_board_basic produces shorter output
_add("basic_summary_short", [
    _rect("r1", 0, 0, 100, 50, "A"),
    _rect("r2", 200, 0, 100, 50, "B"),
    _arrow("a1", [{"x": 100, "y": 25}, {"x": 200, "y": 25}]),
], [
    lambda d: len(d) <= 360,
])


def run() -> dict[str, object]:
    results = {"passed": 0, "failed": 0, "total": 0, "details": []}

    for name, shapes, checks in CASES:
        # Use basic summary for the basic_summary test, full describe otherwise
        if name == "basic_summary_short":
            desc = summarize_board_basic(shapes)
        else:
            desc = describe_board(shapes)

        for i, check in enumerate(checks):
            results["total"] += 1
            try:
                ok = check(desc)
            except Exception:
                ok = False
            if ok:
                results["passed"] += 1
            else:
                results["failed"] += 1
            results["details"].append({
                "name": f"{name}[{i}]",
                "pass": ok,
                "description_preview": desc[:120],
            })

    # Also test split_board_chunks
    long_desc = describe_board([_rect(f"r{i}", i * 50, 0, 100, 60, f"Item{i}") for i in range(15)])
    chunks = split_board_chunks(long_desc)
    results["total"] += 1
    ok = all(len(c) <= 400 for c in chunks) and len(chunks) >= 1
    if ok:
        results["passed"] += 1
    else:
        results["failed"] += 1
    results["details"].append({
        "name": "chunks_within_limit",
        "pass": ok,
        "num_chunks": len(chunks),
    })

    return results


if __name__ == "__main__":
    res = run()
    print(f"\nBoard Describer Eval: {res['passed']}/{res['total']} passed")
    for d in res["details"]:
        status = "PASS" if d["pass"] else "FAIL"
        print(f"  [{status}] {d['name']}: {d.get('description_preview', '')}")
    sys.exit(0 if res["failed"] == 0 else 1)
