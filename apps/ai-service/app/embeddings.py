from __future__ import annotations

import os
import threading
from collections.abc import Sequence
from typing import TYPE_CHECKING

import numpy as np

from app.config import get_settings

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

_model: SentenceTransformer | None = None
_model_lock = threading.Lock()


def is_model_loaded() -> bool:
    """Return True if the sentence-transformers model has already been loaded."""
    return _model is not None


def warm_up_embeddings() -> None:
    """Eagerly initialize the embedding model (intended for background warm-up)."""
    _get_model()


def _get_model() -> SentenceTransformer:
    global _model
    if _model is not None:
        return _model

    with _model_lock:
        if _model is not None:
            return _model

        from sentence_transformers import SentenceTransformer

        settings = get_settings()
        cache_dir = settings.model_cache_dir.strip() if settings.model_cache_dir else None
        if cache_dir:
            os.makedirs(cache_dir, exist_ok=True)

        _model = SentenceTransformer(
            settings.embedding_model_name,
            cache_folder=cache_dir,
            device="cpu",
        )
        return _model


def embed(texts: Sequence[str], batch_size: int = 32) -> list[list[float]]:
    """Compute 384-dimensional L2-normalised embeddings in batches."""
    text_list = list(texts)
    if not text_list:
        return []

    model = _get_model()
    raw_vectors = model.encode(
        text_list,
        batch_size=batch_size,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=False,
    )
    vectors = np.asarray(raw_vectors, dtype=np.float32)
    if vectors.ndim == 1:
        vectors = vectors.reshape(1, -1)

    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    safe_norms = np.where(norms > 0, norms, 1.0)
    normalized = vectors / safe_norms
    return [row.astype(float).tolist() for row in normalized]
