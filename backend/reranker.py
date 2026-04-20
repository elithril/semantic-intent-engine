"""Cross-encoder re-ranking stage.

After the bi-encoder (e5) retrieves top-K candidates, we re-score each
(query, passage) pair with a cross-encoder that reads them TOGETHER.
Much more precise than bi-encoder on fine-grained distinctions.

Model: `BAAI/bge-reranker-v2-m3` — multilingual (FR/EN), ~570 MB, CPU-viable.
Latency: ~100-300ms on 20 candidates.
"""

from __future__ import annotations

import os
import threading

import torch
from sentence_transformers import CrossEncoder

RERANKER_MODEL = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")


def _best_device() -> str:
    if torch.backends.mps.is_available():
        return "mps"
    if torch.cuda.is_available():
        return "cuda"
    return "cpu"


_DEVICE = _best_device()
_lock = threading.Lock()
_model: CrossEncoder | None = None


def get_model() -> CrossEncoder:
    global _model
    if _model is None:
        with _lock:
            if _model is None:
                _model = CrossEncoder(RERANKER_MODEL, device=_DEVICE)
    return _model


def rerank(query: str, candidates: list[dict], text_field: str = "searchable_text") -> list[dict]:
    """Re-score candidates with the cross-encoder. Sorts in place (returns a new sorted list)."""
    if not candidates:
        return []
    model = get_model()
    pairs = [[query, c.get(text_field, c.get("name", ""))] for c in candidates]
    scores = model.predict(pairs, batch_size=16, show_progress_bar=False)

    out = []
    for cand, score in zip(candidates, scores, strict=True):
        c2 = dict(cand)
        c2["rerank_score"] = float(score)
        out.append(c2)
    out.sort(key=lambda c: c["rerank_score"], reverse=True)
    return out
