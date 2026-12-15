from __future__ import annotations

import argparse
import json
import sys

from app.indexer import debug_search


def main() -> int:
    """Query indexed KnowledgeChunk embeddings for a room from the terminal."""
    parser = argparse.ArgumentParser(description="Search indexed room knowledge chunks.")
    parser.add_argument("--room-id", required=True, help="Room UUID or slug")
    parser.add_argument("--query", required=True, help="Search query text")
    parser.add_argument("--k", type=int, default=5, help="Maximum number of results (default: 5)")
    args = parser.parse_args()

    result = debug_search(room_id=args.room_id, query=args.query, k=args.k)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
