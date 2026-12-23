"""Diagram generator: asks the text LLM for a spec, validates it, then auto-layouts."""

from __future__ import annotations

import json
import logging
from typing import Any

import anyio
from pydantic import BaseModel, Field, field_validator

from app.db import get_connection
from app.indexer import _resolve_room_id
from app.layout import layout_diagram
from app.llm import chat_completion
from app.rag import log_ai_interaction
from app.summarizer import _extract_json

logger = logging.getLogger("ai-service")

DIAGRAM_SYSTEM_PROMPT = """You generate diagram specifications as STRICT JSON. Return only JSON, no markdown, no explanation.
The JSON must have this exact structure:
{
  "title": "string",
  "nodes": [{"id": "unique_string", "label": "string", "shape": "rectangle"|"ellipse"|"diamond"}],
  "edges": [{"from": "node_id", "to": "node_id", "label": "string or null"}]
}

Rules:
- Maximum 12 nodes and 16 edges
- Each node id must be unique
- Edges must reference existing node ids
- Use rectangle for processes/services, ellipse for data/users, diamond for decisions

Example for a 3-tier architecture:
{"title":"3-Tier Architecture","nodes":[{"id":"client","label":"Browser Client","shape":"ellipse"},{"id":"api","label":"API Server","shape":"rectangle"},{"id":"db","label":"Database","shape":"rectangle"}],"edges":[{"from":"client","to":"api","label":"HTTP"},{"from":"api","to":"db","label":"SQL"}]}
"""


class DiagramNode(BaseModel):
    id: str = Field(..., min_length=1)
    label: str = Field(..., min_length=1)
    shape: str = Field(default="rectangle")

    @field_validator("shape")
    @classmethod
    def validate_shape(cls, v: str) -> str:
        if v not in ("rectangle", "ellipse", "diamond"):
            return "rectangle"
        return v


class DiagramEdge(BaseModel):
    from_id: str = Field(..., alias="from", min_length=1)
    to_id: str = Field(..., alias="to", min_length=1)
    label: str | None = None

    model_config = {"populate_by_name": True}


class DiagramSpec(BaseModel):
    title: str = Field(default="AI Diagram")
    nodes: list[DiagramNode] = Field(..., max_length=12)
    edges: list[DiagramEdge] = Field(default_factory=list, max_length=16)


def _validate_spec(raw: dict[str, Any]) -> DiagramSpec | None:
    """Parse and validate the LLM output as a DiagramSpec."""
    try:
        return DiagramSpec.model_validate(raw)
    except Exception:
        return None


def _spec_to_dict(spec: DiagramSpec) -> dict[str, Any]:
    """Convert validated spec back to plain dict for layout."""
    node_ids = {n.id for n in spec.nodes}
    # Drop edges referencing unknown nodes
    valid_edges = [e for e in spec.edges if e.from_id in node_ids and e.to_id in node_ids]

    return {
        "title": spec.title,
        "nodes": [{"id": n.id, "label": n.label, "shape": n.shape} for n in spec.nodes],
        "edges": [{"from": e.from_id, "to": e.to_id, "label": e.label} for e in valid_edges],
    }


def _load_existing_shapes(room_id: str) -> list[dict[str, Any]]:
    """Load existing shapes from the room for overlap avoidance."""
    try:
        with get_connection() as conn:
            with conn.cursor() as cur:
                canonical = _resolve_room_id(cur, room_id)
                cur.execute(
                    'SELECT data FROM "Shape" WHERE "roomId" = %s',
                    (canonical,),
                )
                shapes = []
                for row in cur.fetchall():
                    data = row[0]
                    if isinstance(data, str):
                        try:
                            data = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                    if isinstance(data, dict):
                        shapes.append(data)
                return shapes
    except Exception:
        return []


async def generate_diagram(payload: dict[str, Any]) -> dict[str, Any]:
    """Job handler for diagram generation."""
    room_id = payload.get("roomId", "")
    prompt = payload.get("prompt", "").strip()
    user_id = payload.get("userId", "anonymous")

    if not room_id or not prompt:
        raise ValueError("roomId and prompt are required")

    if len(prompt) > 300:
        raise ValueError("Prompt exceeds 300 characters")

    messages = [
        {"role": "system", "content": DIAGRAM_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    raw_response = await chat_completion(messages, num_predict=800)

    # Parse and validate
    parsed = _extract_json(raw_response)
    spec = _validate_spec(parsed) if parsed else None

    if spec is None:
        # Retry once
        retry_messages = messages + [
            {"role": "assistant", "content": raw_response},
            {"role": "user", "content": "Return valid JSON only matching the exact schema. No markdown."},
        ]
        raw_retry = await chat_completion(retry_messages, num_predict=800)
        parsed = _extract_json(raw_retry)
        spec = _validate_spec(parsed) if parsed else None

    if spec is None:
        raise ValueError("Could not generate a valid diagram specification from the LLM")

    # Load existing shapes for overlap avoidance
    existing = await anyio.to_thread.run_sync(lambda: _load_existing_shapes(room_id))

    # Layout
    spec_dict = _spec_to_dict(spec)
    result = layout_diagram(spec_dict, existing_shapes=existing)

    # Log interaction
    try:
        canonical = room_id
        try:
            with get_connection() as conn:
                with conn.cursor() as cur:
                    canonical = _resolve_room_id(cur, room_id)
        except Exception:
            pass

        await anyio.to_thread.run_sync(
            lambda: log_ai_interaction(
                None,
                room_id=canonical,
                user_id=user_id,
                interaction_type="generate",
                prompt=prompt,
                response=json.dumps({"title": spec.title, "nodeCount": len(spec.nodes), "edgeCount": len(spec.edges)}),
                retrieved_chunk_ids=[],
            )
        )
    except Exception as exc:
        logger.warning("Failed to log generate AIInteraction: %s", exc)

    return result
