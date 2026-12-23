"""Tests for diagram spec validation, layout, and overlap avoidance."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")

from app.diagram import DiagramSpec, _validate_spec, _spec_to_dict  # noqa: E402
from app.layout import layout_diagram, _boxes_overlap, NODE_WIDTH, NODE_HEIGHT  # noqa: E402


def _make_spec(nodes=None, edges=None, title="Test"):
    return {
        "title": title,
        "nodes": nodes or [
            {"id": "a", "label": "A", "shape": "rectangle"},
            {"id": "b", "label": "B", "shape": "rectangle"},
            {"id": "c", "label": "C", "shape": "ellipse"},
        ],
        "edges": edges or [
            {"from": "a", "to": "b", "label": "flow"},
            {"from": "b", "to": "c", "label": None},
        ],
    }


def test_validate_spec_valid():
    spec = _validate_spec(_make_spec())
    assert spec is not None
    assert len(spec.nodes) == 3
    assert len(spec.edges) == 2


def test_validate_spec_drops_unknown_shape():
    raw = _make_spec(nodes=[{"id": "x", "label": "X", "shape": "hexagon"}])
    spec = _validate_spec(raw)
    assert spec is not None
    assert spec.nodes[0].shape == "rectangle"  # falls back


def test_validate_spec_too_many_nodes():
    nodes = [{"id": f"n{i}", "label": f"N{i}", "shape": "rectangle"} for i in range(15)]
    spec = _validate_spec({"title": "T", "nodes": nodes, "edges": []})
    assert spec is None  # max 12


def test_spec_to_dict_drops_invalid_edges():
    spec = _validate_spec(_make_spec(
        edges=[
            {"from": "a", "to": "b", "label": "ok"},
            {"from": "a", "to": "unknown", "label": "bad"},
        ]
    ))
    assert spec is not None
    d = _spec_to_dict(spec)
    assert len(d["edges"]) == 1
    assert d["edges"][0]["to"] == "b"


def test_layout_produces_non_overlapping_boxes():
    spec = _make_spec()
    result = layout_diagram(spec)
    shapes = result["shapes"]

    # Only check node shapes (not arrows)
    node_shapes = [s for s in shapes if s["type"] in ("rectangle", "diamond", "ellipse")]
    assert len(node_shapes) == 3

    # Check no overlaps between node shapes
    for i in range(len(node_shapes)):
        for j in range(i + 1, len(node_shapes)):
            assert not _boxes_overlap(node_shapes[i], node_shapes[j]), (
                f"Shapes {node_shapes[i]['id']} and {node_shapes[j]['id']} overlap"
            )


def test_layout_avoids_existing_shapes():
    # Place existing shapes at a known position
    existing = [
        {"type": "rectangle", "x": 100, "y": 100, "width": 200, "height": 200},
    ]
    spec = _make_spec()
    result = layout_diagram(spec, existing_shapes=existing)
    shapes = result["shapes"]

    node_shapes = [s for s in shapes if s["type"] in ("rectangle", "diamond", "ellipse")]
    for s in node_shapes:
        # All new shapes should be offset past the existing shape
        if s["type"] == "ellipse":
            assert s["x"] - s.get("radiusX", 0) >= 300 or s["y"] - s.get("radiusY", 0) >= 300
        else:
            assert s["x"] >= 300 or s["y"] >= 300


def test_layout_includes_arrows():
    spec = _make_spec()
    result = layout_diagram(spec)
    arrows = [s for s in result["shapes"] if s["type"] == "arrow"]
    assert len(arrows) == 2
    for arrow in arrows:
        assert len(arrow["points"]) == 2
        assert arrow["endArrowhead"] == "arrow"


def test_layout_empty_spec():
    result = layout_diagram({"title": "Empty", "nodes": [], "edges": []})
    assert result["shapes"] == []


def test_shapes_match_real_structure():
    """Verify generated shapes have all required fields for the app's Shape types."""
    spec = _make_spec()
    result = layout_diagram(spec)
    for shape in result["shapes"]:
        assert "id" in shape
        assert "type" in shape
        assert "x" in shape
        assert "y" in shape
        assert "strokeColor" in shape
        assert "strokeWidth" in shape
        assert "opacity" in shape

        if shape["type"] == "rectangle":
            assert "width" in shape
            assert "height" in shape
        elif shape["type"] == "diamond":
            assert "width" in shape
            assert "height" in shape
        elif shape["type"] == "ellipse":
            assert "radiusX" in shape
            assert "radiusY" in shape
        elif shape["type"] == "arrow":
            assert "points" in shape
            assert len(shape["points"]) >= 2
            for pt in shape["points"]:
                assert "x" in pt
                assert "y" in pt
