from __future__ import annotations

import json
import sys

from app.db import get_connection
from app.indexer import index_room


def main() -> int:
    """Index chat messages and text shapes for every room in PostgreSQL."""
    totals = {"rooms": 0, "indexed": 0, "skipped": 0, "total": 0}

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT id, slug FROM "Room" ORDER BY "createdAt" ASC')
            rooms = cur.fetchall()

        for room_id, slug in rooms:
            counts = index_room(str(room_id), conn=conn)
            totals["rooms"] += 1
            totals["indexed"] += counts["indexed"]
            totals["skipped"] += counts["skipped"]
            totals["total"] += counts["total"]
            print(json.dumps({"roomId": str(room_id), "slug": slug, **counts}))

    print(json.dumps({"summary": totals}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
