"""POC RAG search backend — FastAPI app.

Pipeline (default flow):
1. Embed query (e5-base multilingual, ~30 ms)
2. Retrieve top-30 from sqlite-vec (~4 ms)
3. Apply intent boosts on specs/price (~1 ms)
4. Keep top-20 after boost
5. Cross-encoder rerank (~150 ms)
6. Return top-K with rerank_score + intent_boost as tiebreaker

Optional toggles:
- `use_llm_expansion=True` : +1 LLM call to expand query into facets, fuse via RRF (+~1 s)
- `use_llm=True`           : +1 LLM call to generate a conversational answer from top-3 (+~1 s)
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

import ollama
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend import db, embedder, intent as intent_mod, llm, query_expansion, reranker
from backend.models import (
    QueryIntentDebug,
    SearchProduct,
    SearchRequest,
    SearchResponse,
    SearchTimings,
)

load_dotenv()

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:7b")
CATALOG_DB_PATH = Path(os.getenv("CATALOG_DB_PATH", "./data/catalog.db"))

# Retrieval pool sizes — tuned for ~500ms warm latency budget on Mac Apple Silicon.
# Intent boost pre-filters, so rerank-12 loses very little vs rerank-20.
RETRIEVE_K = 30  # initial cosine retrieval
RERANK_K = 12  # after intent boost, before cross-encoder

app = FastAPI(title="POC RAG search", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:1234", "http://localhost:3000"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _count_indexed_products() -> int:
    if not CATALOG_DB_PATH.exists():
        return 0
    try:
        with sqlite3.connect(CATALOG_DB_PATH) as con:
            row = con.execute("SELECT COUNT(*) FROM products").fetchone()
            return int(row[0]) if row else 0
    except sqlite3.Error:
        return 0


def _probe_ollama() -> dict:
    try:
        client = ollama.Client(host=OLLAMA_HOST)
        resp = client.list()
        names = [m.model for m in resp.models]
        return {
            "reachable": True,
            "available_models": names,
            "llm_model_available": LLM_MODEL in names,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "reachable": False,
            "error": str(exc),
            "llm_model_available": False,
        }


@app.get("/health")
def health() -> dict:
    ollama_status = _probe_ollama()
    indexed = _count_indexed_products()

    overall = "ok"
    if not ollama_status["reachable"]:
        overall = "degraded"
    elif not ollama_status["llm_model_available"]:
        overall = "degraded"

    return {
        "status": overall,
        "products_indexed": indexed,
        "ollama": ollama_status,
        "llm_model": LLM_MODEL,
    }


def _retrieve_with_expansion(
    query: str, facets: list[str], retrieve_k: int
) -> tuple[list[dict], float]:
    """Embed each facet, retrieve top-K, fuse with RRF. Returns (candidates, embed_ms)."""
    t0 = perf_counter()
    all_candidates: dict[str, dict] = {}
    rankings: list[list[str]] = []
    for facet in facets:
        query_emb = embedder.embed_query(facet)
        results = db.search(query_emb, top_k=retrieve_k)
        rankings.append([r["id"] for r in results])
        for r in results:
            if r["id"] not in all_candidates:
                all_candidates[r["id"]] = r
            else:
                # Keep best similarity across facets
                if r["similarity"] > all_candidates[r["id"]]["similarity"]:
                    all_candidates[r["id"]]["similarity"] = r["similarity"]
    embed_ms = (perf_counter() - t0) * 1000

    rrf_scores = query_expansion.reciprocal_rank_fusion(rankings)
    # Overwrite similarity with RRF score (renormalized into [0, 1] approximately)
    # RRF scores for top items are ~0.05 with k=60. Multiply to bring to similar range.
    max_rrf = max(rrf_scores.values()) if rrf_scores else 1.0
    for pid, cand in all_candidates.items():
        cand["similarity"] = rrf_scores.get(pid, 0.0) / max_rrf if max_rrf else 0.0

    candidates = sorted(
        all_candidates.values(), key=lambda c: c["similarity"], reverse=True
    )
    return candidates, embed_ms


@app.post("/search", response_model=SearchResponse)
def search(req: SearchRequest) -> SearchResponse:
    t_total = perf_counter()

    # === 0. Optional query expansion ===
    facets: list[str] | None = None
    t_expansion_ms: float | None = None
    if req.use_llm_expansion:
        t = perf_counter()
        facets = query_expansion.expand(req.query)
        t_expansion_ms = (perf_counter() - t) * 1000

    # === 1. Retrieval (with or without expansion) ===
    if facets:
        candidates, t_embed_ms = _retrieve_with_expansion(req.query, facets, RETRIEVE_K)
        t_search_ms = 0.0  # already included inside _retrieve_with_expansion
        query_emb_preview_source = embedder.embed_query(req.query)
    else:
        t = perf_counter()
        query_emb = embedder.embed_query(req.query)
        t_embed_ms = (perf_counter() - t) * 1000

        t = perf_counter()
        candidates = db.search(query_emb, top_k=RETRIEVE_K)
        t_search_ms = (perf_counter() - t) * 1000
        query_emb_preview_source = query_emb

    # === 2. Intent boost ===
    intent = intent_mod.parse_intent(req.query)
    for c in candidates:
        c["intent_boost"] = intent_mod.compute_boost(c, intent)

    # Keep top-20 by (similarity + intent_boost) to send to reranker
    candidates.sort(
        key=lambda c: c["similarity"] + c.get("intent_boost", 0.0), reverse=True
    )
    shortlist = candidates[:RERANK_K]

    # === 3. Cross-encoder re-ranking ===
    t = perf_counter()
    reranked = reranker.rerank(req.query, shortlist)
    t_rerank_ms = (perf_counter() - t) * 1000

    # === 4. Final score = rerank + intent_boost (boost acts as small tiebreaker) ===
    for c in reranked:
        c["final_score"] = c["rerank_score"] + c.get("intent_boost", 0.0)
    reranked.sort(key=lambda c: c["final_score"], reverse=True)
    final = reranked[: req.top_k]

    products = [
        SearchProduct(
            id=c["id"],
            name=c["name"],
            price_usd=c.get("price_usd"),
            image_url=c.get("image_url"),
            specs=c.get("specs", {}),
            enriched=c.get("enriched", {}),
            similarity=round(c["similarity"], 4),
            intent_boost=round(c.get("intent_boost", 0.0), 4),
            rerank_score=round(c.get("rerank_score", 0.0), 4),
            final_score=round(c.get("final_score", 0.0), 4),
        )
        for c in final
    ]

    # === 5. Optional LLM generation on top of the final list ===
    llm_response: str | None = None
    t_llm_ms: float | None = None
    if req.use_llm and final:
        t = perf_counter()
        try:
            llm_response = llm.generate(req.query, final)
        except Exception as exc:  # noqa: BLE001
            llm_response = f"[llm unavailable: {exc}]"
        t_llm_ms = (perf_counter() - t) * 1000

    t_total_ms = (perf_counter() - t_total) * 1000

    return SearchResponse(
        products=products,
        llm_response=llm_response,
        timings=SearchTimings(
            embedding_ms=round(t_embed_ms, 2),
            search_ms=round(t_search_ms, 2),
            rerank_ms=round(t_rerank_ms, 2),
            expansion_ms=round(t_expansion_ms, 2) if t_expansion_ms is not None else None,
            llm_ms=round(t_llm_ms, 2) if t_llm_ms is not None else None,
            total_ms=round(t_total_ms, 2),
        ),
        query_embedding_preview=[
            round(float(x), 4) for x in query_emb_preview_source[:5].tolist()
        ],
        intent=QueryIntentDebug(**asdict(intent)),
        expanded_facets=facets,
    )
