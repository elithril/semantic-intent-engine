"""Singleton wrapper around the sentence-transformers e5 model.

e5 requires prefixing:
- user queries with "query: "
- indexed passages with "passage: "
Normalized embeddings let us use L2 (or cosine) interchangeably.
"""

from __future__ import annotations

import os
import threading

import numpy as np
import torch
from sentence_transformers import SentenceTransformer

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "intfloat/multilingual-e5-base")
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "768"))


def _best_device() -> str:
    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


_DEVICE = _best_device()
_lock = threading.Lock()
_model: SentenceTransformer | None = None


def get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                _model = SentenceTransformer(EMBEDDING_MODEL, device=_DEVICE)
    return _model


def embed_query(text: str) -> np.ndarray:
    model = get_model()
    return model.encode(f"query: {text}", normalize_embeddings=True)


def embed_passage(text: str) -> np.ndarray:
    model = get_model()
    return model.encode(f"passage: {text}", normalize_embeddings=True)


def embed_passages(texts: list[str]) -> np.ndarray:
    model = get_model()
    return model.encode(
        [f"passage: {t}" for t in texts],
        normalize_embeddings=True,
        batch_size=16,
        show_progress_bar=False,
    )
