"""Tests for the job queue system (sync mode and Redis-unreachable fallback)."""

from __future__ import annotations

import asyncio
import os

import pytest

os.environ.setdefault("INTERNAL_API_KEY", "test-internal-key")
os.environ["AI_QUEUE_MODE"] = "sync"
os.environ["REDIS_URL"] = "redis://localhost:1/0"  # deliberately unreachable

from app.jobs import (  # noqa: E402
    _in_process_jobs,
    enqueue,
    get_job,
    heavy_semaphore,
    register_handler,
)


@pytest.fixture(autouse=True)
def _reset_jobs():
    """Clear in-process jobs between tests."""
    _in_process_jobs.clear()
    yield
    _in_process_jobs.clear()


async def _dummy_handler(payload: dict) -> dict:
    return {"echo": payload.get("msg", "ok")}


async def _slow_handler(payload: dict) -> dict:
    await asyncio.sleep(0.3)
    return {"done": True}


async def _failing_handler(payload: dict) -> dict:
    raise RuntimeError("Boom!")


@pytest.mark.anyio
async def test_sync_job_lifecycle():
    """Enqueue a job in sync mode and verify it completes."""
    register_handler("test_echo", _dummy_handler)
    job_id = await enqueue("test_echo", {"msg": "hello"})
    assert job_id

    # Give the background task a moment to run
    await asyncio.sleep(0.2)

    result = await get_job(job_id)
    assert result is not None
    assert result["status"] == "done"
    assert result["result"]["echo"] == "hello"


@pytest.mark.anyio
async def test_job_error_handling():
    """Jobs that raise should end up in error status."""
    register_handler("test_fail", _failing_handler)
    job_id = await enqueue("test_fail", {})
    await asyncio.sleep(0.2)

    result = await get_job(job_id)
    assert result is not None
    assert result["status"] == "error"
    assert "Boom!" in result["error"]


@pytest.mark.anyio
async def test_unknown_job_returns_none():
    """Getting a non-existent job returns None."""
    result = await get_job("non-existent-id")
    assert result is None


@pytest.mark.anyio
async def test_semaphore_serialises_jobs():
    """Two jobs should be serialised by the heavy semaphore."""
    register_handler("test_slow", _slow_handler)

    # Track the execution order
    started: list[float] = []
    finished: list[float] = []

    original = _slow_handler

    async def tracking_handler(payload: dict) -> dict:
        import time

        started.append(time.monotonic())
        result = await original(payload)
        finished.append(time.monotonic())
        return result

    register_handler("test_slow", tracking_handler)

    job1 = await enqueue("test_slow", {})
    job2 = await enqueue("test_slow", {})

    # Wait for both to complete
    for _ in range(20):
        await asyncio.sleep(0.2)
        r1 = await get_job(job1)
        r2 = await get_job(job2)
        if r1 and r2 and r1["status"] in ("done", "error") and r2["status"] in ("done", "error"):
            break

    r1 = await get_job(job1)
    r2 = await get_job(job2)
    assert r1 is not None and r1["status"] == "done"
    assert r2 is not None and r2["status"] == "done"

    # Verify serialisation: second job started after first finished
    assert len(started) == 2
    assert len(finished) == 2
    # The second start should be >= the first finish (semaphore)
    assert started[1] >= finished[0] - 0.05  # small tolerance


@pytest.mark.anyio
async def test_redis_unreachable_fallback():
    """When Redis URL is unreachable, jobs still run in-process."""
    register_handler("test_echo", _dummy_handler)
    job_id = await enqueue("test_echo", {"msg": "fallback"})
    await asyncio.sleep(0.2)

    result = await get_job(job_id)
    assert result is not None
    assert result["status"] == "done"
    assert result["result"]["echo"] == "fallback"
