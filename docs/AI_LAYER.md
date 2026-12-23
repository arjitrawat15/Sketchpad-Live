# AI Layer Architecture

The AI layer adds intelligent features to Sketchpad Live without requiring a
GPU. All LLM inference runs through **Ollama** (`qwen2.5:1.5b`) and all
embeddings use a local sentence-transformers model (384-dim).

## Service Overview

```
Browser  -->  Next.js web (proxy routes)  -->  FastAPI ai-service  -->  Ollama
                                                      |
                                                      +--> PostgreSQL + pgvector
                                                      +--> Redis (job queue)
```

| Component      | Location               | Role                                                                 |
| -------------- | ---------------------- | -------------------------------------------------------------------- |
| **ai-service** | `apps/ai-service/`     | FastAPI backend: LLM orchestration, embeddings, job queue            |
| **web proxy**  | `apps/web/app/api/ai/` | Next.js API routes that authenticate users and forward to ai-service |
| **ws-backend** | `apps/ws-backend/`     | WebSocket server: relays AI status notifications between clients     |
| **Redis**      | Docker service         | Job queue backend (falls back to in-process async if unavailable)    |

## Features

### 1. Room Summarizer (`/summarize-room`)

- **Type:** Background job (poll `/jobs/{id}`)
- **Handler:** `app/summarizer.py`
- **Flow:** Loads shapes + chat from DB, builds board description, asks LLM for
  structured JSON (summary, key_points, action_items, open_questions)
- **Robustness:** Tolerant JSON extraction (strips code fences, regex fallback),
  field clamping (max 5 key points, 6 action items, 3 questions), empty-room
  short circuit

### 2. Diagram Generator (`/generate-diagram`)

- **Type:** Background job
- **Handler:** `app/diagram.py` + `app/layout.py`
- **Flow:** Takes a text prompt, asks LLM for a `DiagramSpec` (nodes + edges),
  then deterministically lays out shapes using topological rank layering
- **Layout:** `app/layout.py` — ranks nodes by dependency depth, positions in
  layers with H_GAP/V_GAP spacing, offsets past existing shapes, generates
  rectangle/ellipse/diamond nodes and arrow connectors with edge-to-edge routing

### 3. Explain Selection (`/explain`)

- **Type:** Background job
- **Handler:** `app/explainer.py`
- **Flow:** Loads selected shapes, generates board description via
  `describe_board()`, asks LLM for a plain-language explanation (max 100 words)

### 4. Live Summary (`/live-summary`)

- **Type:** Synchronous with async polish
- **Handler:** `app/live_summary.py`
- **Flow:** Returns a cached deterministic summary immediately, then
  asynchronously polishes via LLM. Uses content-hash based cache invalidation

### 5. RAG Ask (`/ask`)

- **Type:** Async (awaited, not job-queued)
- **Handler:** `app/rag.py`
- **Flow:** Embeds the question, retrieves top-k similar chunks from pgvector,
  builds context messages with live summary as chunk [0], asks LLM, selects
  cited sources

### 6. Board Description (`app/board_describer.py`)

- **Type:** Pure function (no I/O)
- **Role:** Deterministic English description of shapes, layout, containment,
  and connections. Used by summarizer, explainer, and live summary

## Job Queue

**Module:** `app/jobs.py`

- Uses Redis `BLPOP` for distributed job processing
- Falls back to in-process `asyncio.create_task` if Redis is unavailable
- `asyncio.Semaphore(1)` ensures only one heavy LLM job runs at a time
- Jobs have 1-hour TTL, states: `pending` -> `running` -> `done` / `error`
- Registered handlers: `summarize`, `generate`, `explain`

## WebSocket Notifications

The ws-backend relays two AI-related message types:

- **`ai_status`** —
  `{state: "started"|"done"|"error", kind: "generate"|"summarize"}` — toast
  notifications
- **`ai_generate_result`** — `{count: N}` — shape count after diagram generation

Both are notification-only (no shape data), rate-limited (10/min per socket),
and room-verified.

## Authentication

All ai-service endpoints require `X-Internal-Token` header matching
`INTERNAL_API_KEY`. The Next.js proxy routes handle user authentication (JWT)
and add this header when forwarding.

## Environment Variables

| Variable                 | Default                             | Description                             |
| ------------------------ | ----------------------------------- | --------------------------------------- |
| `REDIS_URL`              | `redis://redis:6379/0`              | Redis connection for job queue          |
| `AI_QUEUE_MODE`          | `redis`                             | `redis` or `sync` (in-process fallback) |
| `OLLAMA_BASE_URL`        | `http://host.docker.internal:11434` | Ollama API URL                          |
| `OLLAMA_MODEL`           | `qwen2.5:1.5b`                      | Text LLM model name                     |
| `OLLAMA_TIMEOUT_SECONDS` | `120`                               | LLM request timeout                     |
| `INTERNAL_API_KEY`       | —                                   | Shared secret for ai-service auth       |
| `RAG_TOP_K`              | `5`                                 | Number of chunks to retrieve            |
| `RAG_MIN_SIMILARITY`     | `0.25`                              | Minimum cosine similarity threshold     |

## Testing

```bash
cd apps/ai-service

# Unit tests (67 tests, no external deps)
make test
# or: python -m pytest tests/ -v

# Evaluation suite (4 suites)
make eval
# or: python -m evals.run_all
```

### Eval Suites

| Suite           | Module                          | What it tests                                               |
| --------------- | ------------------------------- | ----------------------------------------------------------- |
| Board Describer | `evals/board_describer_eval.py` | Counts, labels, containment, connections, length cap        |
| RAG             | `evals/rag_eval.py`             | Message building, truncation, source selection, citations   |
| Diagram         | `evals/diagram_eval.py`         | Layout: overlap avoidance, offset, edge dropping, structure |
| Summary         | `evals/summary_eval.py`         | JSON extraction, field validation/clamping, empty room      |

## Constraints

- **8GB RAM, no GPU** — all models run on CPU via Ollama
- **No streaming** — all responses are complete JSON
- **No vision/VLM** — board understanding is via `describe_board()` text
  description
- **No Prisma schema changes** — uses existing Shape, Chat, KnowledgeChunk,
  AIInteraction tables
- **One heavy LLM job at a time** — asyncio.Semaphore prevents OOM
