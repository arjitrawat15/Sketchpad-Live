"""Evaluation for diagram layout: node placement, overlap avoidance, arrow routing.

Tests the deterministic layout engine without LLM calls.
"""

from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("INTERNAL_API_KEY", "eval-key")
os.environ["AI_QUEUE_MODE"] = "sync"

from app.layout import layout_diagram, NODE_WIDTH, NODE_HEIGHT


def _spec(title, nodes, edges):
    return {"title": title, "nodes": nodes, "edges": edges}


def _rects_overlap(a, b):
    """Check if two rectangle shapes overlap."""
    ax, ay = a["x"], a["y"]
    aw = a.get("width", NODE_WIDTH)
    ah = a.get("height", NODE_HEIGHT)
    bx, by = b["x"], b["y"]
    bw = b.get("width", NODE_WIDTH)
    bh = b.get("height", NODE_HEIGHT)
    return not (ax + aw <= bx or bx + bw <= ax or ay + ah <= by or by + bh <= ay)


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

    # 1. Simple linear graph: A -> B -> C
    spec1 = _spec("Linear", [
        {"id": "A", "label": "Start"},
        {"id": "B", "label": "Middle"},
        {"id": "C", "label": "End"},
    ], [
        {"from": "A", "to": "B"},
        {"from": "B", "to": "C"},
    ])
    r1 = layout_diagram(spec1, [])
    check("linear_produces_shapes", len(r1["shapes"]) >= 3)
    check("linear_has_summary", len(r1.get("summary", "")) > 0)

    # Separate node shapes from arrow shapes
    nodes1 = [s for s in r1["shapes"] if s.get("type") in ("rectangle", "ellipse", "diamond")]
    arrows1 = [s for s in r1["shapes"] if s.get("type") == "arrow"]
    check("linear_has_3_nodes", len(nodes1) == 3)
    check("linear_has_2_arrows", len(arrows1) == 2)

    # 2. No overlap between any pair of nodes
    for i, a in enumerate(nodes1):
        for b in nodes1[i + 1:]:
            if _rects_overlap(a, b):
                check(f"no_overlap_{a.get('label', a['id'])}_{b.get('label', b['id'])}", False)
                break
        else:
            continue
        break
    else:
        check("no_node_overlaps_linear", True)

    # 3. Diamond graph: A -> B, A -> C, B -> D, C -> D
    spec2 = _spec("Diamond", [
        {"id": "A", "label": "A"},
        {"id": "B", "label": "B"},
        {"id": "C", "label": "C"},
        {"id": "D", "label": "D"},
    ], [
        {"from": "A", "to": "B"},
        {"from": "A", "to": "C"},
        {"from": "B", "to": "D"},
        {"from": "C", "to": "D"},
    ])
    r2 = layout_diagram(spec2, [])
    nodes2 = [s for s in r2["shapes"] if s.get("type") in ("rectangle", "ellipse", "diamond")]
    check("diamond_has_4_nodes", len(nodes2) == 4)

    # No overlaps in diamond layout
    has_overlap = False
    for i, a in enumerate(nodes2):
        for b in nodes2[i + 1:]:
            if _rects_overlap(a, b):
                has_overlap = True
                break
        if has_overlap:
            break
    check("no_node_overlaps_diamond", not has_overlap)

    # 4. Empty spec produces no shapes
    spec_empty = _spec("Empty", [], [])
    r_empty = layout_diagram(spec_empty, [])
    check("empty_spec_no_shapes", len(r_empty["shapes"]) == 0)

    # 5. Offset past existing shapes
    existing = [{"x": 0, "y": 0, "width": 500, "height": 300, "type": "rectangle"}]
    r_offset = layout_diagram(spec1, existing)
    offset_nodes = [s for s in r_offset["shapes"] if s.get("type") in ("rectangle", "ellipse", "diamond")]
    check("offset_past_existing", all(s["x"] >= 500 for s in offset_nodes))

    # 6. Edge references to invalid nodes are dropped
    spec_bad = _spec("BadEdge", [
        {"id": "A", "label": "A"},
    ], [
        {"from": "A", "to": "MISSING"},
    ])
    r_bad = layout_diagram(spec_bad, [])
    bad_arrows = [s for s in r_bad["shapes"] if s.get("type") == "arrow"]
    check("bad_edge_dropped", len(bad_arrows) == 0)

    # 7. All shapes have required fields
    for s in r1["shapes"]:
        check(f"shape_{s['id']}_has_id", "id" in s)
        check(f"shape_{s['id']}_has_type", "type" in s)

    return results


if __name__ == "__main__":
    res = run()
    print(f"\nDiagram Eval: {res['passed']}/{res['total']} passed")
    for d in res["details"]:
        status = "PASS" if d["pass"] else "FAIL"
        print(f"  [{status}] {d['name']}")
    sys.exit(0 if res["failed"] == 0 else 1)
