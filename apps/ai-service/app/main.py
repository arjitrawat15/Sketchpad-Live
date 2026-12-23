import asyncio
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

import anyio
from fastapi import FastAPI, Request, Response

from app.config import get_settings
from app.embeddings import warm_up_embeddings
from app.jobs import close_redis, init_redis, start_worker, stop_worker
from app.llm import warm_up_llm
from app.routers import ai, health


class JsonFormatter(logging.Formatter):
    """Emit structured JSON log lines."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": self.formatTime(record, self.datefmt),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key in ("request_id", "method", "path", "status_code", "latency_ms"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        return json.dumps(payload)


def configure_logging(log_level: str) -> logging.Logger:
    level = getattr(logging, log_level.upper(), logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(level)

    service_logger = logging.getLogger("ai-service")
    service_logger.setLevel(level)
    return service_logger


# Validate required configuration on import/startup so missing secrets fail fast.
settings = get_settings()
logger = configure_logging(settings.log_level)


async def _background_warm_up() -> None:
    try:
        await anyio.to_thread.run_sync(warm_up_embeddings)
    except Exception as exc:
        logger.warning("Embedding warm-up failed (ignored): %s", exc)
    await warm_up_llm()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_settings()
    logger.info("AI service started")
    await init_redis()
    await start_worker()
    warmup_task = asyncio.create_task(_background_warm_up())
    try:
        yield
    finally:
        if not warmup_task.done():
            warmup_task.cancel()
        await stop_worker()
        await close_redis()
        logger.info("AI service shutting down")


# CORS is intentionally disabled by default; only apps/web should proxy requests here.
app = FastAPI(
    title="Sketchpad Live AI Service",
    version="0.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next) -> Response:
    request_id = request.headers.get("X-Request-Id") or uuid.uuid4().hex
    start = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-Id"] = request_id
        return response
    finally:
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "HTTP request processed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": status_code,
                "latency_ms": latency_ms,
            },
        )


app.include_router(health.router)
app.include_router(ai.router)
