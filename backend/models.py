"""Pydantic schemas for the POC RAG API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, description="Free-text customer intent")
    top_k: int = Field(6, ge=1, le=20)
    use_llm: bool = Field(False, description="If true, run the Ollama generation layer on top")
    use_llm_expansion: bool = Field(
        False,
        description="If true, expand the query into 3 facets via LLM before retrieval (+~1s latency)",
    )


class SearchProduct(BaseModel):
    id: str
    name: str
    price_usd: float | None = None
    image_url: str | None = None
    specs: dict[str, Any]
    enriched: dict[str, Any]
    similarity: float
    intent_boost: float = 0.0
    rerank_score: float | None = None
    final_score: float | None = None


class SearchTimings(BaseModel):
    embedding_ms: float
    search_ms: float
    rerank_ms: float | None = None
    expansion_ms: float | None = None
    llm_ms: float | None = None
    total_ms: float


class QueryIntentDebug(BaseModel):
    wants_high_quality: bool = False
    wants_budget: bool = False
    wants_large: bool = False
    wants_small: bool = False
    wants_wall: bool = False
    wants_fridge: bool = False
    wants_desk: bool = False
    wants_event: bool = False
    wants_gift: bool = False


class SearchResponse(BaseModel):
    products: list[SearchProduct]
    llm_response: str | None = None
    timings: SearchTimings
    query_embedding_preview: list[float]
    intent: QueryIntentDebug | None = None
    expanded_facets: list[str] | None = None
