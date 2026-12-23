"""Evaluation for RAG pipeline: message building, truncation, source selection.

Tests the deterministic parts of the RAG pipeline without hitting Ollama.
"""

from __future__ import annotations

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("INTERNAL_API_KEY", "eval-key")
os.environ["AI_QUEUE_MODE"] = "sync"

from app.rag import build_rag_messages, select_sources, RetrievedChunk, extract_cited_numbers


def _chunk(id, content, source_type="chat", similarity=0.9):
    return RetrievedChunk(
        id=id, room_id="room-1", source_type=source_type,
        source_id=f"src-{id}", content=content, similarity=similarity,
    )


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

    # Test build_rag_messages
    chunks = [_chunk(f"c{i}", f"Chunk {i} about topic {i}") for i in range(5)]

    messages = build_rag_messages(chunks, "What is topic 1?")
    check("rag_messages_has_system", messages[0]["role"] == "system")
    check("rag_messages_has_user", any(m["role"] == "user" for m in messages))
    check("rag_messages_includes_question", any("topic 1" in m["content"] for m in messages))
    check("rag_messages_includes_chunks", any("Chunk 0" in m["content"] for m in messages))

    # Test with live summary
    messages_with_summary = build_rag_messages(chunks, "Summarize", live_summary="Board has 3 rectangles.")
    check("rag_messages_with_live_summary", any("3 rectangles" in m["content"] for m in messages_with_summary))

    # Test that live_summary appears as [0]
    check("live_summary_is_chunk_zero", any("[0]" in m["content"] and "live summary" in m["content"] for m in messages_with_summary))

    # Test extract_cited_numbers
    check("extract_cites_basic", extract_cited_numbers("See [1] and [3]") == {1, 3})
    check("extract_cites_none", extract_cited_numbers("No citations here") == set())
    check("extract_cites_zero", 0 in extract_cited_numbers("According to [0] the board shows..."))

    # Test select_sources with citations
    answer_with_cites = "Based on [1] and [2], the topic is clear."
    sources = select_sources(chunks[:3], answer_with_cites)
    # Should return cited sources (index 1 and 2 map to chunks[0] and chunks[1])
    check("select_sources_returns_list", isinstance(sources, list))
    check("select_sources_non_empty", len(sources) > 0)

    # Test select_sources without citations returns all
    answer_no_cites = "The topic is about general things."
    sources_all = select_sources(chunks[:3], answer_no_cites)
    check("select_sources_fallback_all", len(sources_all) == 3)

    return results


if __name__ == "__main__":
    res = run()
    print(f"\nRAG Eval: {res['passed']}/{res['total']} passed")
    for d in res["details"]:
        status = "PASS" if d["pass"] else "FAIL"
        print(f"  [{status}] {d['name']}")
    sys.exit(0 if res["failed"] == 0 else 1)
