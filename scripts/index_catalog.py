"""Embed + insert enriched catalog into SQLite/sqlite-vec (one-shot).

Reads `data/catalog_enriched.json` (output of enrich_catalog.py) and writes
`data/catalog.db` with both the products table and the products_vec virtual table.
Idempotent: wipes the DB file and re-indexes from scratch.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# Make sibling `backend` package importable when running as a script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend import db, embedder  # noqa: E402

CATALOG_ENRICHED_PATH = Path(os.getenv("CATALOG_ENRICHED_PATH", "./data/catalog_enriched.json"))


def main() -> int:
    if not CATALOG_ENRICHED_PATH.exists():
        print(
            f"ERROR: {CATALOG_ENRICHED_PATH} not found. Run scripts/enrich_catalog.py first.",
            file=sys.stderr,
        )
        return 1

    products = json.loads(CATALOG_ENRICHED_PATH.read_text())
    print(f"indexing {len(products)} products...")

    t0 = time.time()
    _ = embedder.get_model()
    print(f"embedder loaded in {int((time.time() - t0) * 1000)}ms")

    t0 = time.time()
    texts = [p["searchable_text"] for p in products]
    embeddings = embedder.embed_passages(texts)
    print(f"embedded {len(texts)} passages in {int((time.time() - t0) * 1000)}ms")

    # Fresh DB
    if db.CATALOG_DB_PATH.exists():
        db.CATALOG_DB_PATH.unlink()
    db.CATALOG_DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    con = db._connect()
    try:
        db.init_schema(con)
        for product, embedding in zip(products, embeddings, strict=True):
            db.insert_product(con, product, embedding)
        con.commit()
    finally:
        con.close()

    print(f"wrote index to {db.CATALOG_DB_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
