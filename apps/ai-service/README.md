# Sketchpad Live AI Service

FastAPI service for Sketchpad Live AI capabilities. Currently includes local CPU
sentence embeddings (`sentence-transformers/all-MiniLM-L6-v2`, 384-dim) and
pgvector indexing/debug search over `KnowledgeChunk`. All unimplemented AI
generation endpoints return HTTP `501 Not Implemented` and require
`X-Internal-Token`.

## Environment Variables

| Variable           | Required | Default   | Description                                              |
| ------------------ | -------- | --------- | -------------------------------------------------------- |
| `INTERNAL_API_KEY` | Yes      | —         | Shared secret sent by `apps/web` (`X-Internal-Token`)    |
| `DATABASE_URL`     | For DB   | —         | PostgreSQL connection string (`database` host in Docker) |
| `MODEL_CACHE_DIR`  | No       | `/models` | Directory where sentence-transformers weights are cached |
| `LOG_LEVEL`        | No       | `info`    | Python/Uvicorn log level                                 |
| `PORT`             | No       | `8000`    | Port to bind when running locally                        |

## Run Locally

```bash
cd apps/ai-service
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
cp .env.example .env
# Edit .env and set INTERNAL_API_KEY and DATABASE_URL
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Run tests:

```bash
pytest
```

Backfill all rooms or run a terminal debug query:

```bash
python -m scripts.backfill
python -m scripts.query --room-id <room-uuid-or-slug> --query "architecture" --k 5
```

## Run with Docker

From the repository root (with `INTERNAL_API_KEY` and `DATABASE_URL` set in root
`.env`):

```bash
docker compose build ai-service
docker compose up -d ai-service
```

Or build and start the entire stack:

```bash
docker compose up -d --build
```
