"""Acceptance suite — validates retrieval relevance on the 12 plan cases.

Two levels of strictness:
- `test_semantic_search_relevance` : at least one expected ID in top-6
- `test_top_2_match`               : at least one expected ID in top-2 (quality of ranking)
"""

from __future__ import annotations

import pytest

ACCEPTANCE_CASES = [
    # Dimension 1 — vague usage intent
    ("un truc pour décorer mon salon", ["canvas_11x14", "framed_canvas_11x14", "poster_16x20"]),
    ("something to put on my fridge", ["framed_magnet_4x4", "framed_magnet_4x6"]),

    # Dimension 2 — photo quality / technical constraint
    ("photo floue prise au smartphone", ["print_4x6", "print_4x4", "print_2x3"]),
    ("high resolution photo for a big print", ["poster_20x30", "poster_24x36", "canvas_16x20"]),

    # Dimension 3 — recipient / gift
    ("cadeau pour ma grand-mère", ["framed_canvas_8x10", "framed_canvas_11x14"]),
    ("gift for my mom's birthday", ["framed_canvas_8x10", "canvas_11x14"]),

    # Dimension 4 — geometric constraint
    ("quelque chose de carré", ["canvas_12x12", "print_4x4", "print_8x8"]),
    ("square format for Instagram photos", ["print_4x4", "print_8x8", "canvas_12x12"]),

    # Dimension 5 — material / style
    ("rendu naturel style bois", ["wood_panel_5x7", "wood_panel_8x10", "bamboo_panel_8x10"]),
    ("industrial metal look", ["metal_panel_11x14"]),

    # Dimension 6 — business context
    ("mouse pad with my dog's photo", ["mouse_pad_9x7.75"]),
    ("banderole pour un anniversaire", ["banner_2x6", "banner_2x8", "adhesive_banner_2x6"]),
]


@pytest.mark.parametrize("query,expected_ids", ACCEPTANCE_CASES)
def test_semantic_search_relevance(search_client, query, expected_ids):
    """At least one expected ID must be in the top-6."""
    response = search_client.post("/search", json={"query": query, "top_k": 6})
    assert response.status_code == 200
    returned_ids = [p["id"] for p in response.json()["products"]]
    overlap = set(returned_ids) & set(expected_ids)
    assert overlap, (
        f"Query {query!r} returned {returned_ids}, expected at least one of {expected_ids}"
    )


@pytest.mark.parametrize("query,expected_ids", ACCEPTANCE_CASES)
def test_top_2_match(search_client, query, expected_ids):
    """Stricter: at least one expected ID in the top-2."""
    response = search_client.post("/search", json={"query": query, "top_k": 2})
    returned_ids = [p["id"] for p in response.json()["products"]]
    overlap = set(returned_ids) & set(expected_ids)
    assert overlap, (
        f"Query {query!r} top-2 was {returned_ids}, expected at least one of {expected_ids}"
    )


def test_health(search_client):
    response = search_client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["products_indexed"] == 50
    assert data["ollama"]["reachable"] is True


def test_latency_budget(search_client):
    """Retrieval-only total should stay under 500ms (warm cache) — generous for CI."""
    # Warm-up
    search_client.post("/search", json={"query": "warm up", "top_k": 3})
    # Measure
    response = search_client.post("/search", json={"query": "canvas gift", "top_k": 6})
    assert response.json()["timings"]["total_ms"] < 500
