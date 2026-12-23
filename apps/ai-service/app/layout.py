"""Deterministic auto-layout for AI-generated diagram specs.

Converts a {title, nodes, edges} spec into real shape JSON matching the app's
Shape types (rectangle, ellipse, diamond, arrow) with layered layout.
"""

from __future__ import annotations

import math
import uuid
from typing import Any

# Layout constants
NODE_WIDTH = 180
NODE_HEIGHT = 80
H_GAP = 40  # horizontal gap between nodes
V_GAP = 60  # vertical gap between layers
ARROW_OFFSET = 4  # padding from box edge for arrow endpoints

# Default styling
DEFAULT_STROKE_COLOR = "#4c6ef5"
DEFAULT_STROKE_WIDTH = 2
DEFAULT_FILL_COLOR = "transparent"
DEFAULT_OPACITY = 1
DEFAULT_FONT_SIZE = 16
DEFAULT_FONT_FAMILY = "sans-serif"

SHAPE_TYPE_MAP = {
    "rectangle": "rectangle",
    "ellipse": "ellipse",
    "diamond": "diamond",
}


def _gen_id() -> str:
    return f"shape_{uuid.uuid4().hex[:12]}"


def _rank_nodes(
    nodes: list[dict[str, str]],
    edges: list[dict[str, Any]],
) -> list[list[str]]:
    """Assign layers by topological rank (longest-path from roots)."""
    node_ids = {n["id"] for n in nodes}
    adjacency: dict[str, list[str]] = {nid: [] for nid in node_ids}
    in_degree: dict[str, int] = {nid: 0 for nid in node_ids}

    for edge in edges:
        src = edge["from"]
        dst = edge["to"]
        if src in node_ids and dst in node_ids:
            adjacency[src].append(dst)
            in_degree[dst] = in_degree.get(dst, 0) + 1

    # Longest-path layering via BFS
    rank: dict[str, int] = {}
    queue = [nid for nid in node_ids if in_degree.get(nid, 0) == 0]
    if not queue:
        queue = list(node_ids)  # cycle fallback

    for nid in queue:
        rank.setdefault(nid, 0)

    visited = set()
    bfs = list(queue)
    while bfs:
        current = bfs.pop(0)
        if current in visited:
            continue
        visited.add(current)
        for neighbor in adjacency.get(current, []):
            new_rank = rank.get(current, 0) + 1
            if new_rank > rank.get(neighbor, 0):
                rank[neighbor] = new_rank
            bfs.append(neighbor)

    # Assign unvisited nodes
    for nid in node_ids:
        if nid not in rank:
            rank[nid] = 0

    # Group by rank
    max_rank = max(rank.values()) if rank else 0
    layers: list[list[str]] = [[] for _ in range(max_rank + 1)]
    for nid, r in rank.items():
        layers[r].append(nid)

    # Sort each layer for determinism
    for layer in layers:
        layer.sort()

    return layers


def _compute_positions(
    layers: list[list[str]],
    existing_shapes: list[dict[str, Any]] | None = None,
) -> dict[str, tuple[float, float]]:
    """Compute (x, y) positions for each node, avoiding existing shapes."""
    # Find bounding box of existing shapes to offset
    offset_x = 100.0
    offset_y = 100.0

    if existing_shapes:
        max_x = 0.0
        max_y = 0.0
        for s in existing_shapes:
            sx = float(s.get("x", 0))
            sy = float(s.get("y", 0))
            sw = float(s.get("width", s.get("radiusX", 0) * 2 if s.get("type") == "ellipse" else 0))
            sh = float(s.get("height", s.get("radiusY", 0) * 2 if s.get("type") == "ellipse" else 0))
            max_x = max(max_x, sx + sw)
            max_y = max(max_y, sy + sh)

        # Place to the right of existing content
        if max_x > 0:
            offset_x = max_x + 100
        if max_y > 0 and max_x == 0:
            offset_y = max_y + 100

    positions: dict[str, tuple[float, float]] = {}
    for layer_idx, layer in enumerate(layers):
        layer_width = len(layer) * NODE_WIDTH + (len(layer) - 1) * H_GAP
        start_x = offset_x + (max(len(l) for l in layers) * (NODE_WIDTH + H_GAP) - layer_width) / 2

        for node_idx, nid in enumerate(layer):
            x = start_x + node_idx * (NODE_WIDTH + H_GAP)
            y = offset_y + layer_idx * (NODE_HEIGHT + V_GAP)
            positions[nid] = (x, y)

    return positions


def _node_to_shape(
    node: dict[str, str],
    pos: tuple[float, float],
) -> dict[str, Any]:
    """Convert a node spec to a real shape dict."""
    shape_type = SHAPE_TYPE_MAP.get(node.get("shape", "rectangle"), "rectangle")
    shape_id = _gen_id()
    x, y = pos

    base = {
        "id": shape_id,
        "type": shape_type,
        "x": x,
        "y": y,
        "strokeColor": DEFAULT_STROKE_COLOR,
        "strokeWidth": DEFAULT_STROKE_WIDTH,
        "fillColor": DEFAULT_FILL_COLOR,
        "opacity": DEFAULT_OPACITY,
        "label": node.get("label", ""),
        "labelFontSize": DEFAULT_FONT_SIZE,
    }

    if shape_type == "rectangle":
        base["width"] = NODE_WIDTH
        base["height"] = NODE_HEIGHT
        base["borderRadius"] = 8
    elif shape_type == "diamond":
        base["width"] = NODE_WIDTH
        base["height"] = NODE_HEIGHT
    elif shape_type == "ellipse":
        base["radiusX"] = NODE_WIDTH / 2
        base["radiusY"] = NODE_HEIGHT / 2
        # For ellipse, x/y is the center
        base["x"] = x + NODE_WIDTH / 2
        base["y"] = y + NODE_HEIGHT / 2

    return base


def _edge_to_arrow(
    edge: dict[str, Any],
    positions: dict[str, tuple[float, float]],
    node_shapes: dict[str, dict[str, Any]],
) -> dict[str, Any] | None:
    """Convert an edge spec to an arrow shape."""
    src_id = edge["from"]
    dst_id = edge["to"]

    if src_id not in positions or dst_id not in positions:
        return None

    src_shape = node_shapes[src_id]
    dst_shape = node_shapes[dst_id]

    # Compute center points
    if src_shape["type"] == "ellipse":
        src_cx = src_shape["x"]
        src_cy = src_shape["y"]
    else:
        src_cx = src_shape["x"] + src_shape.get("width", NODE_WIDTH) / 2
        src_cy = src_shape["y"] + src_shape.get("height", NODE_HEIGHT) / 2

    if dst_shape["type"] == "ellipse":
        dst_cx = dst_shape["x"]
        dst_cy = dst_shape["y"]
    else:
        dst_cx = dst_shape["x"] + dst_shape.get("width", NODE_WIDTH) / 2
        dst_cy = dst_shape["y"] + dst_shape.get("height", NODE_HEIGHT) / 2

    # Compute edge connection points (from box edge)
    dx = dst_cx - src_cx
    dy = dst_cy - src_cy
    dist = math.hypot(dx, dy) or 1.0

    # Source exit point
    if src_shape["type"] == "ellipse":
        rx = src_shape.get("radiusX", NODE_WIDTH / 2)
        ry = src_shape.get("radiusY", NODE_HEIGHT / 2)
        angle = math.atan2(dy, dx)
        src_x = src_cx + (rx + ARROW_OFFSET) * math.cos(angle)
        src_y = src_cy + (ry + ARROW_OFFSET) * math.sin(angle)
    else:
        hw = src_shape.get("width", NODE_WIDTH) / 2 + ARROW_OFFSET
        hh = src_shape.get("height", NODE_HEIGHT) / 2 + ARROW_OFFSET
        # Intersect with box edge
        if abs(dx) * hh > abs(dy) * hw:
            t = hw / abs(dx) if dx != 0 else 0
        else:
            t = hh / abs(dy) if dy != 0 else 0
        src_x = src_cx + dx * t
        src_y = src_cy + dy * t

    # Dest entry point
    if dst_shape["type"] == "ellipse":
        rx = dst_shape.get("radiusX", NODE_WIDTH / 2)
        ry = dst_shape.get("radiusY", NODE_HEIGHT / 2)
        angle = math.atan2(-dy, -dx)
        dst_x = dst_cx + (rx + ARROW_OFFSET) * math.cos(angle)
        dst_y = dst_cy + (ry + ARROW_OFFSET) * math.sin(angle)
    else:
        hw = dst_shape.get("width", NODE_WIDTH) / 2 + ARROW_OFFSET
        hh = dst_shape.get("height", NODE_HEIGHT) / 2 + ARROW_OFFSET
        if abs(dx) * hh > abs(dy) * hw:
            t = hw / abs(dx) if dx != 0 else 0
        else:
            t = hh / abs(dy) if dy != 0 else 0
        dst_x = dst_cx - dx * t
        dst_y = dst_cy - dy * t

    label = edge.get("label") or ""

    return {
        "id": _gen_id(),
        "type": "arrow",
        "x": min(src_x, dst_x),
        "y": min(src_y, dst_y),
        "points": [
            {"x": src_x, "y": src_y},
            {"x": dst_x, "y": dst_y},
        ],
        "strokeColor": DEFAULT_STROKE_COLOR,
        "strokeWidth": DEFAULT_STROKE_WIDTH,
        "fillColor": DEFAULT_FILL_COLOR,
        "opacity": DEFAULT_OPACITY,
        "label": label,
        "labelFontSize": 14,
        "startArrowhead": None,
        "endArrowhead": "arrow",
    }


def _boxes_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """Check if two shapes' bounding boxes overlap."""
    def bbox(s: dict[str, Any]) -> tuple[float, float, float, float]:
        if s["type"] == "ellipse":
            cx, cy = s["x"], s["y"]
            rx = s.get("radiusX", NODE_WIDTH / 2)
            ry = s.get("radiusY", NODE_HEIGHT / 2)
            return (cx - rx, cy - ry, cx + rx, cy + ry)
        x, y = s["x"], s["y"]
        w = s.get("width", NODE_WIDTH)
        h = s.get("height", NODE_HEIGHT)
        return (x, y, x + w, y + h)

    ax1, ay1, ax2, ay2 = bbox(a)
    bx1, by1, bx2, by2 = bbox(b)
    return ax1 < bx2 and ax2 > bx1 and ay1 < by2 and ay2 > by1


def layout_diagram(
    spec: dict[str, Any],
    existing_shapes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Convert a diagram spec into positioned shape JSON.

    Args:
        spec: {title, nodes: [{id, label, shape}], edges: [{from, to, label}]}
        existing_shapes: current shapes on the board to avoid overlap

    Returns:
        {shapes: [...], summary: str}
    """
    nodes = spec.get("nodes", [])
    edges = spec.get("edges", [])

    if not nodes:
        return {"shapes": [], "summary": "Empty diagram"}

    # Validate and filter edges to known nodes
    node_ids = {n["id"] for n in nodes}
    valid_edges = [e for e in edges if e["from"] in node_ids and e["to"] in node_ids]

    # Compute layout
    layers = _rank_nodes(nodes, valid_edges)
    positions = _compute_positions(layers, existing_shapes)

    # Create node shapes
    node_lookup = {n["id"]: n for n in nodes}
    node_shapes: dict[str, dict[str, Any]] = {}
    result_shapes: list[dict[str, Any]] = []

    for nid, pos in positions.items():
        node = node_lookup.get(nid)
        if not node:
            continue
        shape = _node_to_shape(node, pos)
        node_shapes[nid] = shape
        result_shapes.append(shape)

    # Create arrow shapes
    for edge in valid_edges:
        arrow = _edge_to_arrow(edge, positions, node_shapes)
        if arrow:
            result_shapes.append(arrow)

    title = spec.get("title", "AI Diagram")
    summary = f"Generated '{title}' with {len(nodes)} nodes and {len(valid_edges)} edges."

    return {"shapes": result_shapes, "summary": summary}
