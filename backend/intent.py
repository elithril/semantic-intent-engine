"""Detect explicit intent signals in the user query and return score boosts.

Rule-based, no ML. Runs in <1ms. The returned delta is added to the similarity
score before re-ranking. Boosts in the 0.05-0.20 range (similarity is in [-1, 1]).
"""

from __future__ import annotations

from dataclasses import dataclass

# Keyword sets (lowercase); we lower+strip the query before matching.
HIGH_QUALITY_HINTS = {
    "high quality", "high-quality", "haute qualité", "haute qualite",
    "premium", "beau", "belle", "design", "classe", "chic", "luxe",
    "luxury", "elegant", "élégant", "elegante", "sophistiqué",
    "haut de gamme", "statement",
}

BUDGET_HINTS = {
    "cheap", "pas cher", "peu cher", "budget", "affordable",
    "abordable", "petit budget", "bon marché", "bon marche",
    "inexpensive", "low-cost",
}

LARGE_HINTS = {
    "grand", "grande", "gros", "big", "large", "huge", "enormous",
    "oversized", "statement",
}

SMALL_HINTS = {
    "petit", "petite", "small", "tiny", "portable", "pocket", "mini",
}

WALL_HINTS = {
    "salon", "living room", "mur", "wall", "décorer", "decorate",
    "decoration", "décoration", "home decor", "home decoration",
    "chambre", "bedroom", "entrée", "entrance", "hallway", "couloir",
    "déco", "deco",
}

FRIDGE_HINTS = {
    "frigo", "fridge", "kitchen", "cuisine", "refrigerator", "aimant",
}

DESK_HINTS = {
    "bureau", "desk", "office", "home office", "gaming",
}

EVENT_HINTS = {
    "banderole", "banner", "event", "evenement", "événement", "party",
    "fête", "fete", "reception", "réception", "ceremony", "cérémonie",
}

GIFT_HINTS = {
    "cadeau", "gift", "present", "souvenir", "offrir",
}

# Archetype detection based on product id substring.
ARCHETYPES: dict[str, list[str]] = {
    "framed_canvas": ["framed_canvas_"],
    "canvas": ["canvas_"],
    "wall_panel": ["_panel_", "board_print_"],
    "poster": ["poster_", "adhesive_poster_"],
    "retro_print": ["retro_print_"],
    "small_print": ["print_"],
    "magnet": ["_magnet_"],
    "mouse_pad": ["mouse_pad"],
    "banner": ["banner_", "adhesive_banner_"],
    "card": ["_flat_card_", "folded_"],
}

WALL_ARCHETYPES = {"canvas", "framed_canvas", "wall_panel", "poster"}
NON_WALL_ARCHETYPES = {"magnet", "mouse_pad", "banner", "card"}


def _contains_any(text: str, needles: set[str]) -> bool:
    return any(needle in text for needle in needles)


def archetype(pid: str) -> str:
    # Check most specific first (framed_canvas before canvas, retro_print before print)
    for arch, substrings in ARCHETYPES.items():
        if any(s in pid for s in substrings):
            return arch
    return "other"


@dataclass(frozen=True)
class QueryIntent:
    wants_high_quality: bool = False
    wants_budget: bool = False
    wants_large: bool = False
    wants_small: bool = False
    wants_wall: bool = False
    wants_fridge: bool = False
    wants_desk: bool = False
    wants_event: bool = False
    wants_gift: bool = False

    @property
    def has_any_signal(self) -> bool:
        return any(
            (
                self.wants_high_quality,
                self.wants_budget,
                self.wants_large,
                self.wants_small,
                self.wants_wall,
                self.wants_fridge,
                self.wants_desk,
                self.wants_event,
                self.wants_gift,
            )
        )


def parse_intent(query: str) -> QueryIntent:
    q = query.lower().strip()
    return QueryIntent(
        wants_high_quality=_contains_any(q, HIGH_QUALITY_HINTS),
        wants_budget=_contains_any(q, BUDGET_HINTS),
        wants_large=_contains_any(q, LARGE_HINTS),
        wants_small=_contains_any(q, SMALL_HINTS),
        wants_wall=_contains_any(q, WALL_HINTS),
        wants_fridge=_contains_any(q, FRIDGE_HINTS),
        wants_desk=_contains_any(q, DESK_HINTS),
        wants_event=_contains_any(q, EVENT_HINTS),
        wants_gift=_contains_any(q, GIFT_HINTS),
    )


def compute_boost(product: dict, intent: QueryIntent) -> float:
    """Delta to add to the cosine similarity score, in [-0.30, +0.30] practically."""
    if not intent.has_any_signal:
        return 0.0

    boost = 0.0
    pid = product["id"]
    price = float(product.get("price_usd") or 0.0)
    size_max = float((product.get("specs", {}) or {}).get("size_max_inches") or 0.0)
    arch = archetype(pid)

    # Quality / price coherence
    if intent.wants_high_quality:
        if price >= 40 or size_max >= 11:
            boost += 0.10
        if price < 15:
            boost -= 0.15

    if intent.wants_budget:
        if price < 15:
            boost += 0.10
        if price > 40:
            boost -= 0.10

    # Size coherence
    if intent.wants_large:
        if size_max >= 14:
            boost += 0.10
        elif size_max < 8:
            boost -= 0.08

    if intent.wants_small:
        if size_max <= 6:
            boost += 0.05
        elif size_max > 16:
            boost -= 0.05

    # Room / archetype coherence
    if intent.wants_wall:
        if arch in WALL_ARCHETYPES:
            boost += 0.08
        if arch in NON_WALL_ARCHETYPES:
            boost -= 0.12

    if intent.wants_fridge:
        if arch == "magnet":
            boost += 0.20
        elif arch in WALL_ARCHETYPES:
            boost -= 0.05

    if intent.wants_desk:
        if arch == "mouse_pad":
            boost += 0.18

    if intent.wants_event:
        if arch == "banner":
            boost += 0.15

    if intent.wants_gift:
        # Gift-worthy: framed, panels, bamboo, wood
        if arch in {"framed_canvas", "wall_panel"}:
            boost += 0.06
        # Too cheap to be a gift
        if price < 2.0:
            boost -= 0.05

    return boost
