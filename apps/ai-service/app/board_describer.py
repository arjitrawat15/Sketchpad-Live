from __future__ import annotations

import json
import math
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

MAX_DESCRIPTION_CHARS = 1500
DEFAULT_CHUNK_CHARS = 400
CONTAINER_TYPES = frozenset({"rectangle", "diamond", "ellipse"})
CONNECTOR_TYPES = frozenset({"arrow", "line"})

_TYPE_NAMES: dict[str, tuple[str, str]] = {
    "rectangle": ("rectangle", "rectangles"),
    "diamond": ("diamond", "diamonds"),
    "ellipse": ("ellipse", "ellipses"),
    "arrow": ("arrow", "arrows"),
    "line": ("line", "lines"),
    "pencil": ("freehand drawing", "freehand drawings"),
    "text": ("text label", "text labels"),
}


@dataclass
class ShapeInfo:
    index: int
    shape_id: str
    shape_type: str
    label: str
    text: str
    x1: float
    y1: float
    x2: float
    y2: float
    start_point: tuple[float, float] | None = None
    end_point: tuple[float, float] | None = None
    effective_label: str = ""

    @property
    def cx(self) -> float:
        return (self.x1 + self.x2) / 2.0

    @property
    def cy(self) -> float:
        return (self.y1 + self.y2) / 2.0

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def area(self) -> float:
        return self.width * self.height


def _coerce_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_raw_shape(item: Any) -> dict[str, Any] | None:
    if isinstance(item, str):
        try:
            item = json.loads(item)
        except json.JSONDecodeError:
            return None
    if isinstance(item, dict):
        return item
    return None


def _extract_points(raw: dict[str, Any]) -> list[tuple[float, float]]:
    points_raw = raw.get("points")
    if not isinstance(points_raw, list):
        return []
    parsed: list[tuple[float, float]] = []
    for pt in points_raw:
        if isinstance(pt, dict) and "x" in pt and "y" in pt:
            parsed.append((_coerce_float(pt["x"]), _coerce_float(pt["y"])))
    return parsed


def _build_shape_info(index: int, raw: dict[str, Any]) -> ShapeInfo | None:
    shape_type = str(raw.get("type") or "").strip().lower()
    if not shape_type:
        return None

    shape_id = str(raw.get("id") or f"shape_{index}")
    label = raw.get("label").strip() if isinstance(raw.get("label"), str) else ""
    text = raw.get("text").strip() if isinstance(raw.get("text"), str) else ""
    x = _coerce_float(raw.get("x"))
    y = _coerce_float(raw.get("y"))

    start_point: tuple[float, float] | None = None
    end_point: tuple[float, float] | None = None

    if shape_type in {"rectangle", "diamond"}:
        w = abs(_coerce_float(raw.get("width")))
        h = abs(_coerce_float(raw.get("height")))
        x1, y1, x2, y2 = x, y, x + w, y + h
    elif shape_type == "ellipse":
        rx = abs(_coerce_float(raw.get("radiusX")))
        ry = abs(_coerce_float(raw.get("radiusY")))
        x1, y1, x2, y2 = x - rx, y - ry, x + rx, y + ry
    elif shape_type in {"arrow", "line", "pencil"}:
        pts = _extract_points(raw)
        if pts:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            x1, y1, x2, y2 = min(xs), min(ys), max(xs), max(ys)
            start_point = pts[0]
            end_point = pts[-1]
        else:
            x1, y1, x2, y2 = x, y, x, y
            start_point = (x, y)
            end_point = (x, y)
    elif shape_type == "text":
        font_size = max(10.0, _coerce_float(raw.get("fontSize"), 16.0))
        lines = text.splitlines() or [""]
        est_w = max(20.0, max(len(line) for line in lines) * font_size * 0.6)
        est_h = max(font_size, len(lines) * font_size * 1.2)
        x1, y1, x2, y2 = x, y, x + est_w, y + est_h
    else:
        w = abs(_coerce_float(raw.get("width")))
        h = abs(_coerce_float(raw.get("height")))
        x1, y1, x2, y2 = x, y, x + w, y + h

    effective = label or text
    return ShapeInfo(
        index=index,
        shape_id=shape_id,
        shape_type=shape_type,
        label=label,
        text=text,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        start_point=start_point,
        end_point=end_point,
        effective_label=effective,
    )


def _format_count(shape_type: str, count: int) -> str:
    singular, plural = _TYPE_NAMES.get(shape_type, (shape_type, f"{shape_type}s"))
    return f"{count} {singular if count == 1 else plural}"


def _join_list(items: list[str]) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} and {items[1]}"
    return ", ".join(items[:-1]) + f", and {items[-1]}"


def _board_bounds(infos: list[ShapeInfo]) -> tuple[float, float, float, float]:
    return (
        min(s.x1 for s in infos),
        min(s.y1 for s in infos),
        max(s.x2 for s in infos),
        max(s.y2 for s in infos),
    )


def _describe_area(cx: float, cy: float, bounds: tuple[float, float, float, float]) -> str:
    bx1, by1, bx2, by2 = bounds
    bw = bx2 - bx1
    bh = by2 - by1

    h_label = "center"
    if bw >= 40.0:
        rx = (cx - bx1) / bw
        if rx < 0.35:
            h_label = "left"
        elif rx > 0.65:
            h_label = "right"

    v_label = "middle"
    if bh >= 40.0:
        ry = (cy - by1) / bh
        if ry < 0.35:
            v_label = "top"
        elif ry > 0.65:
            v_label = "bottom"

    if v_label == "middle" and h_label == "center":
        return "center"
    if v_label == "middle":
        return h_label
    if h_label == "center":
        return v_label
    return f"{v_label}-{h_label}"


def _point_to_box_distance(px: float, py: float, shape: ShapeInfo) -> float:
    dx = max(shape.x1 - px, 0.0, px - shape.x2)
    dy = max(shape.y1 - py, 0.0, py - shape.y2)
    return math.hypot(dx, dy)


def _shape_ref(shape: ShapeInfo, bounds: tuple[float, float, float, float]) -> str:
    type_word = _TYPE_NAMES.get(shape.shape_type, (shape.shape_type, f"{shape.shape_type}s"))[0]
    if shape.effective_label:
        return f"'{shape.effective_label}'"
    area = _describe_area(shape.cx, shape.cy, bounds)
    if shape.shape_type == "pencil":
        return f"freehand drawing near {area}"
    return f"unlabeled {type_word} near {area}"


def _shape_full_desc(shape: ShapeInfo, bounds: tuple[float, float, float, float]) -> str:
    type_word = _TYPE_NAMES.get(shape.shape_type, (shape.shape_type, f"{shape.shape_type}s"))[0]
    area = _describe_area(shape.cx, shape.cy, bounds)
    if shape.shape_type == "pencil":
        if shape.effective_label:
            return f"Freehand drawing '{shape.effective_label}' near {area}."
        return f"Freehand drawing near {area}."
    if shape.effective_label:
        return f"{type_word.capitalize()} '{shape.effective_label}' in the {area} area."
    return f"Unlabeled {type_word} near {area}."


def _detect_containment(infos: list[ShapeInfo]) -> list[tuple[ShapeInfo, ShapeInfo]]:
    """Return (outer, inner) pairs where inner's center sits inside outer."""
    containers = [s for s in infos if s.shape_type in CONTAINER_TYPES and s.area >= 100.0]
    pairs: list[tuple[ShapeInfo, ShapeInfo]] = []

    for inner in infos:
        if inner.shape_type in CONNECTOR_TYPES:
            continue
        candidates = [
            outer
            for outer in containers
            if outer.index != inner.index
            and outer.area > inner.area
            and (outer.x1 - 8.0) <= inner.cx <= (outer.x2 + 8.0)
            and (outer.y1 - 8.0) <= inner.cy <= (outer.y2 + 8.0)
        ]
        if candidates:
            tightest = min(candidates, key=lambda o: o.area)
            pairs.append((tightest, inner))

            # If an unlabeled container holds a text label, let connections name it by that text.
            if not tightest.effective_label and inner.shape_type == "text" and inner.text:
                tightest.effective_label = inner.text

    return pairs


def _find_nearest_shape(
    point: tuple[float, float],
    targets: list[ShapeInfo],
    threshold: float,
    *,
    exclude_index: int | None = None,
) -> ShapeInfo | None:
    best: ShapeInfo | None = None
    best_score: tuple[float, int] | None = None

    for candidate in targets:
        if exclude_index is not None and candidate.index == exclude_index:
            continue
        dist = _point_to_box_distance(point[0], point[1], candidate)
        if dist > threshold:
            continue
        # Prefer container shapes over raw text when equidistant (e.g., dist == 0 inside both).
        type_priority = 0 if candidate.shape_type in CONTAINER_TYPES else 1
        score = (round(dist, 2), type_priority)
        if best_score is None or score < best_score:
            best_score = score
            best = candidate

    return best


def _detect_connections(
    infos: list[ShapeInfo],
    bounds: tuple[float, float, float, float],
) -> list[str]:
    targets = [s for s in infos if s.shape_type not in CONNECTOR_TYPES]
    bw = bounds[2] - bounds[0]
    bh = bounds[3] - bounds[1]
    diag = math.hypot(bw, bh)
    threshold = max(80.0, min(160.0, 0.15 * diag)) if diag > 0 else 80.0

    sentences: list[str] = []
    for shape in infos:
        if shape.shape_type not in CONNECTOR_TYPES:
            continue
        if not shape.start_point or not shape.end_point:
            continue

        start_match = _find_nearest_shape(shape.start_point, targets, threshold)
        end_match = _find_nearest_shape(
            shape.end_point,
            targets,
            threshold,
            exclude_index=start_match.index if start_match else None,
        )
        # Fallback if the connector starts and ends on the same shape and no second shape matched.
        if start_match and end_match is None:
            same_end = _find_nearest_shape(shape.end_point, targets, threshold)
            if same_end and same_end.index != start_match.index:
                end_match = same_end

        connector_word = "Arrow" if shape.shape_type == "arrow" else "Line"
        label_suffix = f" labeled '{shape.label}'" if shape.label else ""

        if start_match and end_match:
            verb = "from" if shape.shape_type == "arrow" else "between"
            prep = "to" if shape.shape_type == "arrow" else "and"
            sentences.append(
                f"{connector_word}{label_suffix} {verb} {_shape_ref(start_match, bounds)} "
                f"{prep} {_shape_ref(end_match, bounds)}."
            )
        elif start_match:
            end_area = _describe_area(shape.end_point[0], shape.end_point[1], bounds)
            sentences.append(
                f"{connector_word}{label_suffix} from {_shape_ref(start_match, bounds)} toward {end_area}."
            )
        elif end_match:
            start_area = _describe_area(shape.start_point[0], shape.start_point[1], bounds)
            sentences.append(
                f"{connector_word}{label_suffix} from {start_area} to {_shape_ref(end_match, bounds)}."
            )
        else:
            area = _describe_area(shape.cx, shape.cy, bounds)
            sentences.append(f"{connector_word}{label_suffix} in the {area} area.")

    return sentences


def _analyze_shapes(shapes: Iterable[Any]) -> tuple[list[ShapeInfo], tuple[float, float, float, float], list[tuple[ShapeInfo, ShapeInfo]], list[str]]:
    infos: list[ShapeInfo] = []
    for idx, raw_item in enumerate(shapes):
        parsed = _parse_raw_shape(raw_item)
        if not parsed:
            continue
        info = _build_shape_info(idx, parsed)
        if info is not None:
            infos.append(info)

    if not infos:
        return [], (0.0, 0.0, 0.0, 0.0), [], []

    bounds = _board_bounds(infos)
    containment = _detect_containment(infos)
    connections = _detect_connections(infos, bounds)
    return infos, bounds, containment, connections


def _counts_sentence(infos: list[ShapeInfo]) -> str:
    counts = Counter(s.shape_type for s in infos)
    ordered_types = [t for t in ("rectangle", "diamond", "ellipse", "arrow", "line", "pencil", "text") if counts[t]]
    for extra_type in sorted(counts):
        if extra_type not in ordered_types:
            ordered_types.append(extra_type)
    parts = [_format_count(t, counts[t]) for t in ordered_types]
    return f"The board contains {_join_list(parts)}."


def _cap_sentences(sentences: list[str], max_chars: int) -> str:
    chosen: list[str] = []
    total_len = 0
    for sentence in sentences:
        clean = sentence.strip()
        if not clean:
            continue
        added_len = len(clean) + (1 if chosen else 0)
        if total_len + added_len <= max_chars:
            chosen.append(clean)
            total_len += added_len
        elif not chosen:
            chosen.append(clean[: max_chars - 3].rstrip() + "...")
            break
        else:
            break
    return " ".join(chosen)


def _capitalize_first(text: str) -> str:
    if not text:
        return text
    return text[0].upper() + text[1:]


def describe_board(shapes: Iterable[Any]) -> str:
    """Produce a deterministic English description of drawn shapes, layout, containment, and connections."""
    infos, bounds, containment, connections = _analyze_shapes(shapes)
    if not infos:
        return "The board is empty."

    sentences: list[str] = [_counts_sentence(infos)]

    # Track text shapes that only serve as a label inside an unlabeled container so we don't repeat them noisily.
    contained_label_ids = {
        inner.index
        for outer, inner in containment
        if not outer.label and inner.shape_type == "text" and outer.effective_label == inner.text
    }

    for shape in infos:
        if shape.shape_type in CONNECTOR_TYPES:
            continue
        if shape.index in contained_label_ids:
            continue
        sentences.append(_shape_full_desc(shape, bounds))

    for outer, inner in containment:
        if inner.index in contained_label_ids:
            outer_type = _TYPE_NAMES.get(outer.shape_type, (outer.shape_type, f"{outer.shape_type}s"))[0]
            sentences.append(f"Text '{inner.text}' is inside the {outer_type}.")
        else:
            sentences.append(f"{_capitalize_first(_shape_ref(inner, bounds))} is inside {_shape_ref(outer, bounds)}.")

    sentences.extend(connections)

    return _cap_sentences(sentences, MAX_DESCRIPTION_CHARS)


def summarize_board_basic(shapes: Iterable[Any]) -> str:
    """Build a short deterministic 1-3 sentence live summary from shapes."""
    infos, bounds, containment, connections = _analyze_shapes(shapes)
    if not infos:
        return "The board is empty."

    sentences: list[str] = [_counts_sentence(infos)]

    labeled = [
        s
        for s in infos
        if s.shape_type not in CONNECTOR_TYPES and s.effective_label
    ]
    # Deduplicate container+contained text pairs that share the same effective_label.
    seen_labels: set[str] = set()
    labeled_refs: list[str] = []
    for shape in labeled:
        key = shape.effective_label.lower()
        if key in seen_labels:
            continue
        seen_labels.add(key)
        type_word = _TYPE_NAMES.get(shape.shape_type, (shape.shape_type, f"{shape.shape_type}s"))[0]
        labeled_refs.append(f"{type_word} '{shape.effective_label}'")

    if labeled_refs:
        sentences.append(f"Labeled elements include {_join_list(labeled_refs[:6])}.")
    elif containment:
        outer, inner = containment[0]
        sentences.append(f"{_capitalize_first(_shape_ref(inner, bounds))} is inside {_shape_ref(outer, bounds)}.")

    if connections:
        if len(connections) == 1:
            sentences.append(connections[0])
        else:
            sentences.append(" ".join(connections[:2]))

    return _cap_sentences(sentences[:3], 360)


def split_board_chunks(description: str, max_chars: int = DEFAULT_CHUNK_CHARS) -> list[str]:
    """Split a board description into ~400-character chunks on sentence boundaries."""
    cleaned = description.strip()
    if not cleaned or cleaned == "The board is empty.":
        return []

    raw_sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    chunks: list[str] = []
    current = ""

    for sentence in raw_sentences:
        if len(sentence) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            words = sentence.split()
            part = ""
            for word in words:
                candidate = f"{part} {word}".strip()
                if len(candidate) <= max_chars:
                    part = candidate
                else:
                    if part:
                        chunks.append(part)
                    part = word
            if part:
                chunks.append(part)
            continue

        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = sentence

    if current:
        chunks.append(current)

    return chunks
