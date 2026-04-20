"""LLM-based query expansion (OPTIONAL, opt-in via `use_llm_expansion=True`).

Breaks a complex multi-intent query into 2-3 focused facets for independent retrieval,
then fuses the results with Reciprocal Rank Fusion (RRF).

Latency: +500-1500ms (one LLM call). Not in the default flow.
"""

from __future__ import annotations

import json
import os

import ollama

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:7b")

EXPANSION_PROMPT = """You are analyzing a customer search query on a photo printing e-commerce site.

The query: "{query}"

Break it down into 3 concise, independently-searchable facets (one aspect per facet).
Each facet should be 4-10 words. Use the SAME language as the original query.

Examples:
- "je voudrais décorer mon salon avec des photos de haute qualité mais je veux que ce soit design/modern/élégant"
  -> ["décoration murale pour salon", "photos grand format haute qualité", "style moderne design élégant"]
- "cheap cute gift for my sister's birthday"
  -> ["affordable small gift", "cute photo item", "sister birthday present"]
- "souvenir de mon voyage au Japon"
  -> ["souvenir photo voyage", "style asiatique bambou", "photos de voyage Japon"]

Return a JSON object: {{"facets": ["...", "...", "..."]}}. Exactly 3 facets. Nothing else.
"""


def expand(query: str) -> list[str]:
    """Return up to 3 facets of the query, or [query] as fallback on error."""
    client = ollama.Client(host=OLLAMA_HOST)
    try:
        resp = client.chat(
            model=LLM_MODEL,
            messages=[{"role": "user", "content": EXPANSION_PROMPT.format(query=query)}],
            format="json",
            options={"temperature": 0.2, "num_predict": 200},
        )
        data = json.loads(resp.message.content or "{}")
        facets = data.get("facets") or []
        if not isinstance(facets, list) or not facets:
            return [query]
        # Always include the original query as a facet to avoid losing context
        clean = [str(f).strip() for f in facets if isinstance(f, str) and f.strip()]
        return ([query] + clean)[:4]
    except Exception:  # noqa: BLE001 — fail open, fall back to the raw query
        return [query]


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> dict[str, float]:
    """Fuse multiple ranked lists of product ids. Returns {id: rrf_score}."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, pid in enumerate(ranking, start=1):
            scores[pid] = scores.get(pid, 0.0) + 1.0 / (k + rank)
    return scores
