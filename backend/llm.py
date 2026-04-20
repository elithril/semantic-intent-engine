"""Ollama-based RAG generation layer (toggle for POST /search with use_llm=true).

Generates a short, conversational explanation of why the retrieved products
fit the user's intent. Matches the language of the query (FR / EN).
"""

from __future__ import annotations

import os

import ollama

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:7b")


SYSTEM_PROMPT = """You are a friendly photo printing shop assistant.
The customer just ran a semantic search. You've been given the top-3 products the engine returned.

Your job: in 3-4 concise sentences, acknowledge what the customer is looking for and briefly explain why 1-2 of the top products fit.

Rules:
- Match the LANGUAGE of the customer query exactly (French if the query is French, English if English).
- Be warm but not cheesy. No marketing fluff.
- Do NOT list all products one by one. Pick the 1-2 most relevant and mention them by name.
- Do NOT mention technical RAG concepts, embeddings, scores.
- Reference the customer's exact phrasing when possible."""


def _format_product_line(product: dict) -> str:
    enriched = product.get("enriched", {})
    ideal_for = ", ".join(enriched.get("ideal_for", [])[:3])
    price = product.get("price_usd")
    price_str = f"${price:.2f}" if price is not None else "price n/a"
    return f"- {product['name']} ({price_str}) — ideal for: {ideal_for}"


def generate(query: str, top_products: list[dict], num_predict: int = 300) -> str:
    """Generate a short customer-facing explanation of why these products match."""
    summaries = [_format_product_line(p) for p in top_products[:3]]
    user_msg = (
        f"Customer query: {query}\n\n"
        "Top results from the search engine:\n"
        + "\n".join(summaries)
        + "\n\nWrite 3-4 sentences in the same language as the customer query."
    )

    client = ollama.Client(host=OLLAMA_HOST)
    resp = client.chat(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_msg},
        ],
        options={"temperature": 0.5, "num_predict": num_predict},
    )
    return (resp.message.content or "").strip()
