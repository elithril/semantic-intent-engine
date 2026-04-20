"""sqlite-vec vector store + product metadata.

Uses `distance_metric=cosine` so `v.distance` is cosine distance (0 = identical, 2 = opposite).
`similarity = 1 - distance` maps that to a familiar [-1, 1] score (higher = better).
"""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

import numpy as np
import sqlite_vec

CATALOG_DB_PATH = Path(os.getenv("CATALOG_DB_PATH", "./data/catalog.db"))
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "768"))


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(CATALOG_DB_PATH)
    con.enable_load_extension(True)
    sqlite_vec.load(con)
    con.enable_load_extension(False)
    return con


def init_schema(con: sqlite3.Connection) -> None:
    con.executescript(f"""
        CREATE TABLE IF NOT EXISTS products (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            price_usd REAL,
            image_url TEXT,
            specs_json TEXT,
            enriched_json TEXT,
            searchable_text TEXT
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS products_vec USING vec0(
            product_id TEXT PRIMARY KEY,
            embedding FLOAT[{EMBEDDING_DIM}] distance_metric=cosine
        );
    """)
    con.commit()


def insert_product(con: sqlite3.Connection, product: dict, embedding: np.ndarray) -> None:
    con.execute(
        """
        INSERT OR REPLACE INTO products
            (id, name, price_usd, image_url, specs_json, enriched_json, searchable_text)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            product["id"],
            product["name"],
            product.get("price_usd"),
            product.get("image_url"),
            json.dumps(product.get("specs", {})),
            json.dumps(product.get("enriched", {})),
            product.get("searchable_text", ""),
        ),
    )
    con.execute(
        "INSERT OR REPLACE INTO products_vec (product_id, embedding) VALUES (?, ?)",
        (product["id"], embedding.astype(np.float32).tobytes()),
    )


def search(query_embedding: np.ndarray, top_k: int = 6) -> list[dict]:
    con = _connect()
    try:
        rows = con.execute(
            """
            SELECT p.id, p.name, p.price_usd, p.image_url, p.specs_json,
                   p.enriched_json, p.searchable_text, v.distance
            FROM products_vec v
            JOIN products p ON p.id = v.product_id
            WHERE v.embedding MATCH ?
              AND k = ?
            ORDER BY v.distance
            """,
            (query_embedding.astype(np.float32).tobytes(), top_k),
        ).fetchall()
    finally:
        con.close()

    return [
        {
            "id": pid,
            "name": name,
            "price_usd": price,
            "image_url": image_url,
            "specs": json.loads(specs_json),
            "enriched": json.loads(enriched_json),
            "searchable_text": searchable_text or "",
            "similarity": 1.0 - float(distance),
        }
        for (
            pid,
            name,
            price,
            image_url,
            specs_json,
            enriched_json,
            searchable_text,
            distance,
        ) in rows
    ]
