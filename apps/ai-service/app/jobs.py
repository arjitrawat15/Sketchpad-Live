"""Tiny async job queue backed by Redis (preferred) or in-process fallback.

AI_QUEUE_MODE = "redis" (default) | "sync"
Redis mode: jobs stored as Redis hashes with 1-hour TTL, consumed by ONE in-process
asyncio worker started in the FastAPI lifespan. Sync mode runs inline.
If Redis is unreachable at enqueue time, falls back to in-process execution.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import Any, Awaitable, Callable

from app.config import get_settings

logger = logging.getLogger("ai-service")

# Global semaphore: one heavy LLM job at a time
heavy_semaphore = asyncio.Semaphore(1)

# Job handler registry: type -> async callable(payload) -> result dict
_handlers: dict[str, Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]] = {}

# In-process fallback store
_in_process_jobs: dict[str, dict[str, Any]] = {}

# Redis state
_redis_client: Any | None = None
_redis_ok: bool = False
_queue_mode: str = "redis"
_worker_task: asyncio.Task[None] | None = None

REDIS_JOB_PREFIX = "job:"
REDIS_QUEUE_KEY = "ai:job_queue"
JOB_TTL_SECONDS = 3600


def register_handler(job_type: str, handler: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]) -> None:
    """Register an async handler for a job type."""
    _handlers[job_type] = handler


def get_redis_ok() -> bool:
    return _redis_ok


def get_queue_mode() -> str:
    return _queue_mode


async def init_redis() -> None:
    """Try to connect to Redis. If unreachable, log warning and continue."""
    global _redis_client, _redis_ok, _queue_mode

    settings = get_settings()
    _queue_mode = getattr(settings, "ai_queue_mode", "redis")

    if _queue_mode == "sync":
        logger.info("Job queue mode: sync (in-process)")
        return

    redis_url = getattr(settings, "redis_url", "redis://redis:6379/0")
    try:
        import redis.asyncio as aioredis

        client = aioredis.from_url(redis_url, decode_responses=True, socket_connect_timeout=3)
        await client.ping()
        _redis_client = client
        _redis_ok = True
        logger.info("Redis connected: %s", redis_url)
    except Exception as exc:
        _redis_ok = False
        _redis_client = None
        logger.warning("Redis unreachable (%s), falling back to in-process jobs: %s", redis_url, exc)


async def close_redis() -> None:
    """Close Redis connection."""
    global _redis_client, _redis_ok
    if _redis_client:
        try:
            await _redis_client.close()
        except Exception:
            pass
    _redis_client = None
    _redis_ok = False


def _make_job_dict(
    job_id: str,
    job_type: str,
    status: str = "queued",
    progress: str = "",
    result: str = "{}",
    error: str = "",
) -> dict[str, Any]:
    return {
        "id": job_id,
        "type": job_type,
        "status": status,
        "progress": progress,
        "result": result,
        "error": error,
        "createdAt": time.time(),
    }


async def _store_job_redis(job_id: str, job: dict[str, Any]) -> None:
    """Store job hash in Redis with TTL."""
    key = f"{REDIS_JOB_PREFIX}{job_id}"
    await _redis_client.hset(key, mapping={k: str(v) for k, v in job.items()})
    await _redis_client.expire(key, JOB_TTL_SECONDS)


async def _update_job_redis(job_id: str, **fields: Any) -> None:
    key = f"{REDIS_JOB_PREFIX}{job_id}"
    mapping = {k: str(v) for k, v in fields.items()}
    await _redis_client.hset(key, mapping=mapping)


async def _get_job_redis(job_id: str) -> dict[str, Any] | None:
    key = f"{REDIS_JOB_PREFIX}{job_id}"
    data = await _redis_client.hgetall(key)
    if not data:
        return None
    return dict(data)


async def _run_job(job_id: str, job_type: str, payload: dict[str, Any], *, use_redis: bool) -> None:
    """Execute a job under the heavy semaphore."""
    handler = _handlers.get(job_type)
    if not handler:
        err = f"Unknown job type: {job_type}"
        if use_redis:
            await _update_job_redis(job_id, status="error", error=err)
        else:
            if job_id in _in_process_jobs:
                _in_process_jobs[job_id]["status"] = "error"
                _in_process_jobs[job_id]["error"] = err
        return

    # Update to running
    if use_redis:
        await _update_job_redis(job_id, status="running", progress="Processing...")
    else:
        if job_id in _in_process_jobs:
            _in_process_jobs[job_id]["status"] = "running"
            _in_process_jobs[job_id]["progress"] = "Processing..."

    try:
        async with heavy_semaphore:
            result = await handler(payload)
        result_json = json.dumps(result)
        if use_redis:
            await _update_job_redis(job_id, status="done", result=result_json)
        else:
            if job_id in _in_process_jobs:
                _in_process_jobs[job_id]["status"] = "done"
                _in_process_jobs[job_id]["result"] = result_json
    except Exception as exc:
        logger.error("Job %s failed: %s", job_id, exc)
        err_str = str(exc)
        if use_redis:
            await _update_job_redis(job_id, status="error", error=err_str)
        else:
            if job_id in _in_process_jobs:
                _in_process_jobs[job_id]["status"] = "error"
                _in_process_jobs[job_id]["error"] = err_str


async def _redis_worker() -> None:
    """Single worker that consumes jobs from the Redis list."""
    logger.info("Redis job worker started")
    while True:
        try:
            # BLPOP with 2s timeout so we can check for cancellation
            item = await _redis_client.blpop(REDIS_QUEUE_KEY, timeout=2)
            if item is None:
                continue
            _, raw = item
            msg = json.loads(raw)
            job_id = msg["id"]
            job_type = msg["type"]
            payload = msg.get("payload", {})
            await _run_job(job_id, job_type, payload, use_redis=True)
        except asyncio.CancelledError:
            logger.info("Redis job worker cancelled")
            break
        except Exception as exc:
            logger.error("Redis worker error: %s", exc)
            await asyncio.sleep(1)


async def start_worker() -> None:
    """Start the background Redis worker if Redis is available."""
    global _worker_task
    if _redis_ok and _redis_client and _queue_mode != "sync":
        _worker_task = asyncio.create_task(_redis_worker())


async def stop_worker() -> None:
    """Stop the background worker."""
    global _worker_task
    if _worker_task and not _worker_task.done():
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
    _worker_task = None


async def enqueue(job_type: str, payload: dict[str, Any]) -> str:
    """Enqueue a job. Returns the job ID.

    Redis mode: push to list for worker consumption.
    Sync mode or Redis unreachable: run inline in background task.
    """
    job_id = str(uuid.uuid4())

    # Try Redis first
    if _redis_ok and _redis_client and _queue_mode != "sync":
        try:
            job = _make_job_dict(job_id, job_type)
            await _store_job_redis(job_id, job)
            msg = json.dumps({"id": job_id, "type": job_type, "payload": payload})
            await _redis_client.rpush(REDIS_QUEUE_KEY, msg)
            return job_id
        except Exception as exc:
            logger.warning("Redis enqueue failed, falling back to in-process: %s", exc)

    # Fallback: in-process
    job = _make_job_dict(job_id, job_type)
    _in_process_jobs[job_id] = job
    asyncio.create_task(_run_job(job_id, job_type, payload, use_redis=False))
    return job_id


async def get_job(job_id: str) -> dict[str, Any] | None:
    """Get job status. Checks Redis first, then in-process store."""
    if _redis_ok and _redis_client:
        try:
            job = await _get_job_redis(job_id)
            if job:
                # Parse result JSON for the response
                result = job.get("result", "{}")
                try:
                    result = json.loads(result)
                except (json.JSONDecodeError, TypeError):
                    pass
                return {
                    "id": job.get("id", job_id),
                    "type": job.get("type", ""),
                    "status": job.get("status", "unknown"),
                    "progress": job.get("progress", ""),
                    "result": result,
                    "error": job.get("error", ""),
                }
        except Exception as exc:
            logger.warning("Redis get_job failed: %s", exc)

    # Check in-process store
    job = _in_process_jobs.get(job_id)
    if not job:
        return None

    result = job.get("result", "{}")
    if isinstance(result, str):
        try:
            result = json.loads(result)
        except (json.JSONDecodeError, TypeError):
            pass

    return {
        "id": job.get("id", job_id),
        "type": job.get("type", ""),
        "status": job.get("status", "unknown"),
        "progress": job.get("progress", ""),
        "result": result,
        "error": job.get("error", ""),
    }
