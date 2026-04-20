"""Enrich the raw Pictarine catalog via Ollama (one-shot, STRICT edition).

Reads `data/response.json` and writes `data/catalog_enriched.json` with:
- Truthful, archetype-constrained metadata (no hallucinated 'premium/elegant' on $0.29 prints)
- Style tags strictly picked from an allowed list per price tier
- Room/occasion/subject coherent with product archetype (magnet = fridge, not wall art)
- Deterministic facts derived from specs + price (square, size bucket, price tier)
- Name weighting (repeated 3x at start of searchable_text) for stronger signal

Idempotent. Writes incrementally to survive a crash.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

import ollama
from dotenv import load_dotenv

load_dotenv()

OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:7b")
CATALOG_RAW_PATH = Path(os.getenv("CATALOG_RAW_PATH", "./data/response.json"))
CATALOG_ENRICHED_PATH = Path(os.getenv("CATALOG_ENRICHED_PATH", "./data/catalog_enriched.json"))


ENRICHMENT_PROMPT = """You are enriching a product for a photo printing e-commerce semantic search.

Product to enrich:
{fiche}

RULE #1 — TRUTHFULNESS OVER BREADTH.
Only claim attributes this product REALLY has. When in doubt, OMIT. Do not copy-paste generic tags onto every product.

=== STYLE TAGS — ALLOWED LIST BY PRICE ===
Look at price_usd above. Pick 2-4 style_tags STRICTLY from the allowed set for this price tier:
- price < $5:       ['casual', 'playful', 'simple', 'youthful']
- $5 <= price < $15: ['casual', 'playful', 'minimalist', 'cozy', 'simple', 'warm', 'youthful']
- $15 <= price < $40: ['modern', 'minimalist', 'cozy', 'warm', 'vintage', 'retro', 'playful', 'artistic', 'rustic']
- $40 <= price < $80: ['modern', 'elegant', 'timeless', 'chic', 'vintage', 'retro', 'rustic', 'industrial', 'scandinavian', 'bohemian', 'artistic', 'warm']
- price >= $80:      ['premium', 'luxury', 'elegant', 'statement', 'timeless', 'chic', 'professional', 'classic', 'artistic', 'industrial', 'modern']

HARD RULES:
- NEVER claim 'premium', 'luxury', 'elegant', 'timeless', 'professional', 'classic', 'statement', 'sophisticated' on products under $15.
- NEVER claim 'cheap', 'budget' on products over $40.

=== PRODUCT ARCHETYPE — DERIVE CONSTRAINTS ===
From the product id, identify the archetype and apply its constraints.

A) CANVAS / FRAMED_CANVAS (id starts with 'canvas_' or 'framed_canvas_')
   => wall art.
   => rooms: living room, bedroom, hallway, office, entrance.
   => occasions: wedding, anniversary, housewarming, Mother's Day, Father's Day, birthday.
   => photo_subjects: family portrait, wedding, landscape, pet, couple, travel.
   => framed_canvas_* is "gift-worthy, more premium than plain canvas".

B) WALL PANEL (id contains '_panel_' or starts with 'board_print_': wood_panel, metal_panel, acrylic_panel, bamboo_panel, board_print)
   => wall art with material identity. Infer extra style from material:
     * wood_panel => rustic, natural, warm
     * metal_panel => industrial, modern
     * acrylic_panel => modern, chic, sleek
     * bamboo_panel => artistic, natural, zen
     * board_print => affordable wall art, casual
   => rooms: living room, bedroom, office.

C) POSTER / ADHESIVE_POSTER (id starts with 'poster_' or 'adhesive_poster_')
   => affordable wall art. rooms: bedroom, dorm room, kids bedroom, office.
   => photo_subjects: landscape, travel, concert, architecture, event, nature.

D) SMALL PRINT (id starts with 'print_')
   => small casual photo print. NEVER claim 'wall art' or 'home decoration'.
   => rooms: wallet, photo album, desk, small frame, fridge (if small), locker, bulletin board.
   => photo_subjects: everyday photos, smartphone snaps, family moments, kids, pets, travel, selfies.

E) RETRO PRINT (id starts with 'retro_print_')
   => VINTAGE POLAROID-style small prints. Nostalgic look.
   => style_tags MUST include 'vintage' or 'retro'. NEVER claim 'modern' or 'elegant'.

F) MAGNET (id contains '_magnet_')
   => FRIDGE / lockers ONLY. NEVER claim 'wall art'. NEVER 'living room main wall'.
   => rooms: fridge, kitchen, locker, school locker, office cubicle, whiteboard.
   => occasions: small gift, stocking filler, secret santa, housewarming, birthday.
   => photo_subjects: family snapshots, kids, pets, vacation, selfies, funny moments.

G) MOUSE PAD (id starts with 'mouse_pad_')
   => DESK ACCESSORY. NEVER 'wall art', NEVER 'home decor', NEVER 'living room'.
   => rooms: desk, home office, office, gaming setup.
   => occasions: office upgrade, colleague gift, geek gift, back to school, retirement.
   => photo_subjects: a single favorite photo, pet, family, partner.

H) BANNER / ADHESIVE_BANNER (id starts with 'banner_' or 'adhesive_banner_')
   => EVENT SIGNAGE. NEVER 'elegant living room decoration'. NOT for everyday home decor.
   => rooms: event space, party venue, outdoor, wedding venue, reception, ceremony.
   => occasions: wedding reception, birthday party, graduation party, baby shower, bachelorette, anniversary party.

I) FLAT / FOLDED CARD (id contains '_flat_card_' or starts with 'folded_' and contains 'card')
   => GREETING CARDS or INVITATIONS. NEVER 'wall art'.
   => rooms: mailbox, handheld, on a shelf, desk.
   => occasions: wedding invitation, save the date, birth announcement, holiday card, thank you, birthday card, Valentine.
   => 'bundle_N' in the id means a pack of N identical cards for distribution.

J) PHOTOBOOK (id starts with 'photobook_')
   => MULTI-PAGE, MULTI-PHOTO album. Editorial composition with layouts, captions, and multiple photos per page.
   => NOT a single-photo product, NOT wall art. Explicitly call out the multi-page, multi-photo nature.
   => rooms: coffee table, bookshelf, library shelf, night stand, handheld — NOT wall/fridge/desk-accessory.
   => occasions: wedding album, baby album, honeymoon, travel memories, graduation album, anniversary gift, year-in-review, family storytelling, retirement, Christmas gift.
   => photo_subjects: wedding series, baby first year, travel album, family vacation, event coverage, curated collection.
   => semantic_keywords MUST include: 'photobook', 'album photo', 'livre photo', 'multi-page', 'multi-photo', 'composition', 'storytelling', 'mémoire', 'album souvenir'.
   => context_phrases must reflect storytelling / collection (not single-photo): "retracer nos vacances", "un album de notre mariage", "tell the story of our year".

=== OUTPUT — EXACTLY 8 KEYS ===

- "ideal_for" (6-10 items): in the CORRECT CONTEXT for this archetype. Magnet -> "fridge photo, small gift", NOT "living room decoration".
- "avoid_if" (2-4 items): real disqualifying cases.
- "semantic_keywords" (18-28 items): category, materials, size descriptors (small/medium/large/tiny/big/petit/grand), at least 6 French words.
- "context_phrases" (8-12 items): 3-4 French sentences + 4-8 English. Coherent with the archetype.
- "occasions" (2-6 items, [] if truly none).
- "rooms_or_locations" (2-6 items): STRICTLY from the archetype's allowed rooms.
- "photo_subjects" (3-8 items): coherent with the product's intended use.
- "style_tags" (2-4 items): from the allowed list for this price tier ONLY.

=== BILINGUAL ===
- At least 6 FR words in semantic_keywords
- 3-4 full FR phrases in context_phrases
- Useful FR vocab: petit, grand, cadeau, souvenir, mémoire, photo, pour, décorer, salon, cuisine, bureau, mariage, anniversaire, bébé, famille, ami, chambre, frigo, aimant

Output ONLY the JSON object. No markdown, no comments, no extra keys.
"""

REQUIRED_KEYS = {
    "ideal_for",
    "avoid_if",
    "semantic_keywords",
    "context_phrases",
    "occasions",
    "rooms_or_locations",
    "photo_subjects",
    "style_tags",
}


def _build_image_url_map(raw_catalog: dict) -> dict[str, str]:
    """Walk groups/advancedGroups and collect product_id -> projectionUrl."""
    url_map: dict[str, str] = {}
    for group_key in ("groups", "advancedGroups"):
        for group in raw_catalog.get(group_key, []) or []:
            for p in group.get("products", []) or []:
                if p.get("id") and p.get("projectionUrl"):
                    url_map[p["id"]] = p["projectionUrl"]
    return url_map


def _normalize_product(raw: dict, url_map: dict[str, str] | None = None) -> dict:
    labels = raw.get("labels", {})
    price_tiers = raw.get("price", {}).get("tiers", [])
    base_price = price_tiers[0]["unitPrice"] if price_tiers else None
    specs = raw.get("specs", {})
    size = specs.get("size", {})
    dpi = specs.get("dpi", {})
    return {
        "id": raw["id"],
        "name": labels.get("name", raw["id"]),
        "short_name": labels.get("shortName", ""),
        "price_usd": base_price,
        "image_url": (url_map or {}).get(raw["id"]),
        "specs": {
            "size_min_inches": size.get("min"),
            "size_max_inches": size.get("max"),
            "dpi_min": dpi.get("minDpi"),
            "dpi_max": dpi.get("maxDpi"),
            "orientations": specs.get("supportedOrientations", []),
            "edit_mode": specs.get("editMode"),
            "page_count": specs.get("pageCount"),
        },
    }


def _derive_text(product: dict) -> str:
    specs = product["specs"]
    bits: list[str] = []

    size_min = specs.get("size_min_inches")
    size_max = specs.get("size_max_inches")

    if size_min is not None and size_max is not None and size_min == size_max:
        bits.append(
            f"square format carré {size_max}x{size_max} Instagram square "
            f"equal dimensions symmetric"
        )

    if size_max is not None:
        if size_max <= 4:
            bits.append("small tiny pocket-sized petit format")
        elif size_max <= 8:
            bits.append("small to medium portable format moyen")
        elif size_max <= 14:
            bits.append("medium standard wall-sized format standard")
        elif size_max <= 20:
            bits.append("large wall-sized grand format pièce maîtresse")
        else:
            bits.append("extra-large statement-piece oversized très grand format")

    if size_min is not None and size_max is not None:
        if size_min == size_max:
            bits.append(f'{size_min} inch {size_min}"')
        else:
            bits.append(f"{size_min} to {size_max} inches")

    orients = specs.get("orientations", [])
    if orients:
        bits.append("orientations " + " ".join(orients))

    price = product.get("price_usd")
    if price is not None:
        if price < 5:
            bits.append(
                "very cheap under 5 dollars budget super abordable moins de 5 dollars quick gift"
            )
        elif price < 15:
            bits.append(
                "affordable budget 5 to 15 dollars prix abordable petit budget inexpensive"
            )
        elif price < 40:
            bits.append(
                "mid-range reasonable 15 to 40 dollars prix raisonnable moyenne gamme"
            )
        elif price < 80:
            bits.append(
                "premium nice quality 40 to 80 dollars haut de gamme qualité premium cadeau classe"
            )
        else:
            bits.append(
                "luxury high-end statement-piece over 80 dollars haut de gamme luxe investissement"
            )

    return " ".join(bits)


def _build_searchable_text(product: dict, enriched: dict) -> str:
    # Name weighting: repeat 3x at start for stronger signal
    name = product["name"]
    name_weighted = f"{name} {name} {name}"
    parts = [
        name_weighted,
        _derive_text(product),
        " ".join(enriched.get("ideal_for", [])),
        " ".join(enriched.get("semantic_keywords", [])),
        " ".join(enriched.get("context_phrases", [])),
        " ".join(enriched.get("occasions", [])),
        " ".join(enriched.get("rooms_or_locations", [])),
        " ".join(enriched.get("photo_subjects", [])),
        " ".join(enriched.get("style_tags", [])),
    ]
    return " | ".join(p for p in parts if p)


def _enrich_one(client: ollama.Client, product: dict, retries: int = 2) -> dict:
    prompt = ENRICHMENT_PROMPT.format(fiche=json.dumps(product, indent=2))
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = client.chat(
                model=LLM_MODEL,
                messages=[{"role": "user", "content": prompt}],
                format="json",
                options={"temperature": 0.2, "num_predict": 1800},
            )
            content = resp.message.content or ""
            enriched = json.loads(content)
            missing = REQUIRED_KEYS - set(enriched.keys())
            if missing:
                raise ValueError(f"missing keys: {missing}")
            return enriched
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < retries:
                time.sleep(1)
                continue
            raise RuntimeError(
                f"enrichment failed after {retries + 1} attempts: {last_err}"
            ) from last_err
    raise AssertionError("unreachable")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="re-enrich all products")
    args = parser.parse_args()

    if not CATALOG_RAW_PATH.exists():
        print(f"ERROR: raw catalog not found at {CATALOG_RAW_PATH}", file=sys.stderr)
        return 1

    raw_catalog = json.loads(CATALOG_RAW_PATH.read_text())
    raw_products = raw_catalog["products"]
    url_map = _build_image_url_map(raw_catalog)
    print(f"found {len(raw_products)} raw products, {len(url_map)} with image urls")

    existing: dict[str, dict] = {}
    if CATALOG_ENRICHED_PATH.exists() and not args.force:
        existing_list = json.loads(CATALOG_ENRICHED_PATH.read_text())
        for p in existing_list:
            enriched = p.get("enriched", {})
            if REQUIRED_KEYS.issubset(enriched.keys()):
                existing[p["id"]] = p
        print(f"loaded {len(existing)} cached")

    client = ollama.Client(host=OLLAMA_HOST)
    available = [m.model for m in client.list().models]
    if LLM_MODEL not in available:
        print(f"ERROR: model {LLM_MODEL!r} not pulled.", file=sys.stderr)
        return 2

    enriched_catalog: list[dict] = []
    for idx, raw in enumerate(raw_products, 1):
        pid = raw["id"]
        if pid in existing:
            enriched_catalog.append(existing[pid])
            print(f"[{idx:>2}/{len(raw_products)}] skip {pid} (cached)")
            continue
        product = _normalize_product(raw, url_map)
        t0 = time.time()
        enriched = _enrich_one(client, product)
        latency_ms = int((time.time() - t0) * 1000)
        product["enriched"] = enriched
        product["searchable_text"] = _build_searchable_text(product, enriched)
        enriched_catalog.append(product)
        print(f"[{idx:>2}/{len(raw_products)}] {pid} enriched in {latency_ms}ms")
        CATALOG_ENRICHED_PATH.write_text(json.dumps(enriched_catalog, indent=2))

    CATALOG_ENRICHED_PATH.write_text(json.dumps(enriched_catalog, indent=2))
    print(f"\nwrote {len(enriched_catalog)} enriched products to {CATALOG_ENRICHED_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
