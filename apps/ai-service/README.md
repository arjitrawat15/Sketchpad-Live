# Sketchpad Live AI Service

FastAPI service skeleton for future AI capabilities (VLM, RAG, summarizer). All
`/ask`, `/generate-diagram`, `/cleanup-sketch`, `/explain`, `/summarize-room`,
`/search`, and `/caption-snapshot` endpoints currently return HTTP
`501 Not Implemented` and require the `X-Internal-Token` header matching
`INTERNAL_API_KEY`.

## Environment Variables

| Variable           | Required | Default | Description                                           |
| ------------------ | -------- | ------- | ----------------------------------------------------- |
| `INTERNAL_API_KEY` | Yes      | —       | Shared secret sent by `apps/web` (`X-Internal-Token`) |
| `LOG_LEVEL`        | No       | `info`  | Python/Uvicorn log level                              |
| `PORT`             | No       | `8000`  | Port to bind when running locally                     |

## Run Locally

```bash
cd apps/ai-service
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env
# Edit .env and set INTERNAL_API_KEY
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Verify health:

```bash
curl http://localhost:8000/health
```

## Run with Docker

From the repository root (with `INTERNAL_API_KEY` set in the root `.env`):

```bash
docker compose build ai-service
docker compose up -d ai-service
```

Or build and start the entire stack via the `Makefile`:

```bash
make start
```
