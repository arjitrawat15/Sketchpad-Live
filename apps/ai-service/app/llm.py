from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger("ai-service")

_llm_reachable: bool | None = None


class LLMUnavailable(Exception):
    """Raised when Ollama cannot be reached or returns an upstream failure."""


class LLMTimeout(Exception):
    """Raised when an Ollama inference request exceeds the configured timeout."""


def get_cached_llm_reachable() -> bool | None:
    """Return the cached reachability status from the latest warm-up check."""
    return _llm_reachable


async def chat_completion(
    messages: list[dict[str, str]],
    timeout_seconds: float | None = None,
    base_url: str | None = None,
    model: str | None = None,
    num_predict: int = 300,
) -> str:
    """Call Ollama POST /api/chat without streaming and return assistant text."""
    settings = get_settings()
    resolved_base_url = (base_url or settings.ollama_base_url).rstrip("/")
    resolved_model = model or settings.ollama_model
    resolved_timeout = timeout_seconds if timeout_seconds is not None else float(settings.ollama_timeout_seconds)

    payload: dict[str, Any] = {
        "model": resolved_model,
        "messages": messages,
        "stream": False,
        "keep_alive": "30m",
        "options": {
            "temperature": 0.2,
            "num_ctx": 2048,
            "num_predict": num_predict,
        },
    }

    try:
        async with httpx.AsyncClient(timeout=resolved_timeout) as client:
            response = await client.post(f"{resolved_base_url}/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException as exc:
        raise LLMTimeout("Ollama request timed out") from exc
    except (httpx.RequestError, httpx.HTTPStatusError, ValueError) as exc:
        raise LLMUnavailable(f"Ollama request failed: {exc}") from exc

    message = data.get("message") if isinstance(data, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise LLMUnavailable("Unexpected response structure from Ollama")

    return content.strip()


async def warm_up_llm() -> bool:
    """Pre-load the configured Ollama model into host RAM without raising on failure."""
    global _llm_reachable
    try:
        await chat_completion(
            messages=[{"role": "user", "content": "hi"}],
            timeout_seconds=30.0,
            num_predict=1,
        )
        _llm_reachable = True
        logger.info("Ollama warm-up succeeded")
        return True
    except Exception as exc:
        _llm_reachable = False
        logger.warning("Ollama warm-up failed (ignored): %s", exc)
        return False
