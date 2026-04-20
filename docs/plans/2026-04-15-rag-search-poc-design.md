# POC — Recherche sémantique RAG pour catalogue Pictarine

**Date :** 2026-04-15
**Statut :** Design validé, prêt à implémenter
**Auteur :** Nicolas Dolphens (brainstorm avec Claude)

---

## 1. Contexte

Pictarine développe des apps e-commerce mobile de photo printing pour retailers US (Walgreens, CVS). Le catalogue actuel (`response.json`, 50 produits) ne contient que des specs techniques minimales (`name`, `size`, `price`, `DPI`, `orientations`). Pas de finition, pas de cas d'usage, pas de partner, pas de vocabulaire client.

**Objectif du POC :** démontrer qu'une barre de recherche branchée à un backend RAG permet de trouver des produits en tapant **l'intention** ("photo floue de vacances", "cadeau pour ma mère", "quelque chose de carré") plutôt que des mots-clés techniques.

**Double livrable :**
- Un pipeline technique **proche de la prod** (FastAPI, embeddings standards, architecture retrieval + génération optionnelle) que Pictarine pourrait extrapoler vers Cloud SQL/Vertex AI.
- Une **démo fonctionnelle intégrée dans picta-print** pour le weekly tech : pixel-perfect UI, zéro théâtre technique.

**Ce que le POC N'EST PAS :**
- Pas un produit mergeable en `main` (branche dédiée `poc/rag-search`).
- Pas une architecture scalable (50 produits, un seul user = toi).
- Pas un clone fidèle du site (on injecte une search bar dans la homepage existante).

---

## 2. Ce que le POC doit démontrer

Quatre axes de preuve pour le weekly :

1. **Recherche par intention** — "un truc pour décorer mon salon" → canvas et framed canvas remontent, sans que le mot "salon" ou "décoration" soit dans les fiches produit brutes.
2. **Bilinguisme** — la même intention en français et en anglais remonte les mêmes produits. Argument prod : utilisateur US en anglais + démo interne en français = mêmes résultats.
3. **Pédagogique des 3 concepts RAG** :
   - **Embeddings** : transformer du texte en vecteurs qui capturent la sémantique.
   - **Vector search** : rechercher par proximité géométrique dans l'espace vectoriel plutôt que par correspondance de mots-clés.
   - **Retrieval-Augmented Generation** : donner au LLM accès à une base de connaissance au moment de la question (toggle optionnel dans l'UI).
4. **Latences acceptables** — <50ms retrieval pur, <1s avec LLM. Visibles dans le panneau debug de la modale.

---

## 3. Architecture globale

```
┌──────────────────────────┐        ┌────────────────────────────┐        ┌─────────────────────┐
│  picta-print (Next.js)   │        │   Backend RAG (FastAPI)    │        │  Catalogue indexé   │
│  branche poc/rag-search  │        │   localhost:8000           │        │  SQLite + sqlite-vec│
│  localhost:1234          │◄──────►│                            │◄──────►│  data/catalog.db    │
│                          │  HTTP  │   1. reçoit query text     │        │  (~200 Ko)          │
│  - SearchBarHero         │        │   2. embed (e5 multilingue)│        └─────────────────────┘
│  - SearchResultsModal    │        │   3. cosine top-K          │
│  - Panneau debug         │        │   4. Ollama (optionnel)    │
└──────────────────────────┘        └────────────────────────────┘
                                                  │
                                                  ▼
                                    ┌────────────────────────────┐
                                    │   Ollama local (LLM)       │
                                    │   qwen2.5:7b               │
                                    │   - enrichissement offline │
                                    │   - RAG generation online  │
                                    └────────────────────────────┘
```

**3 processus en local :**
- `picta-print` sur `:1234` (Next.js via `pnpm dev`)
- `backend` sur `:8000` (FastAPI via `uvicorn`)
- `ollama serve` sur `:11434` (démon local, `brew services start ollama`)
- Rien d'autre. Pas de Docker, pas de Postgres, pas d'API externe, aucun coût.

---

## 4. Décisions techniques clés (avec justifications)

### 4.1 Backend vectoriel : SQLite + `sqlite-vec` (pas pgvector)

**Choix :** on stocke les embeddings dans un fichier SQLite avec l'extension `sqlite-vec`, interrogée depuis FastAPI via `sqlite3` + `sqlite_vec.load()`.

**Pourquoi pas pgvector :** pgvector apporte tout l'écosystème Postgres (transactions ACID, multi-process, réplication, rôles). Pour 50 produits × 1 process, on paie le prix (Docker + Postgres) sans tirer le bénéfice. L'API vectorielle est identique mathématiquement.

**Refactor prod :** le jour où Pictarine provisionne Cloud SQL avec pgvector, la migration est de ~30 minutes (remplacer la couche DAO, le reste du code est agnostique). Voir annexe §12.1.

**Argumentaire weekly :**
> "sqlite-vec pour simplicité — pgvector aurait imposé Docker pour zéro bénéfice à l'échelle 50 produits. L'API est identique, refactor vers Cloud SQL + pgvector en 30 min."

### 4.2 Modèle d'embedding : `intfloat/multilingual-e5-small`

**Choix :** modèle multilingue de 470 Mo, 384 dimensions, CPU-friendly, top MTEB pour sa classe.

**Pourquoi multilingue :** un user Walgreens tape en anglais, toi au weekly tu tapes en français. Même modèle pour les deux. Un modèle anglais-only (`all-MiniLM-L6-v2` du brief initial) **ne marche pas** pour les queries françaises.

**Convention e5 :** ce modèle exige des préfixes (`"query: ..."` pour les queries, `"passage: ..."` pour les documents indexés). À ne pas oublier côté code.

**Alternative considérée :** `paraphrase-multilingual-MiniLM-L12-v2` (420 Mo). Benchmark similaire, pas de préfixes à gérer. Acceptable fallback si e5 donne des soucis d'install.

### 4.3 Intégration front : branche dédiée dans `picta-print`

**Choix :** on crée `poc/rag-search` dans `Documents/web-apps`, on modifie **uniquement** la homepage (`app/[locale]/(Shop)/(HomePage)/page.tsx`) et on ajoute les composants POC dans un dossier isolé `_poc/`.

**Pourquoi pas projet standalone :** picta-print a déjà tout ce qu'il faut (Next.js App Router, TanStack Query, Tailwind 4, Radix UI). Cloner la homepage pixel-perfect dans un projet neuf coûterait 2-3h pour zéro bénéfice.

**Pourquoi pas injecter dans le header global :** modifier `DesktopHeader.tsx` risque de casser le layout sur d'autres pages (`Account`, `Checkout`, `Editor`...). Scope minimal = homepage seule.

**Conventions à respecter côté picta-print :**
- ESLint + Stylelint stricts (configurés via husky + lint-staged).
- TypeScript strict.
- Imports via alias du workspace (`@web-apps/design-system`, etc.).
- Tous les composants POC dans `_poc/` pour isolation claire et retrait facile si nécessaire.

### 4.4 UI : hero search + modale immersive

**Choix :**
- **Search bar en hero** sur la homepage (au-dessus ou en remplacement du `Banner`).
- **Modale immersive** (backdrop blur, animation) qui s'ouvre au focus/submit et affiche les résultats en grille.
- **Panneau debug** intégré à la modale (collapsible) : scores de similarité, latences, toggle LLM, embedding raw.

**Pourquoi pas dropdown autocomplete :** limité en place, peu d'impact visuel, pas de place pour afficher le panneau debug.

**Pourquoi pas inline grid remplaçant le contenu :** plus invasif, change le layout de la homepage, moins "isolé".

**Pourquoi la modale :**
- Isolation totale du POC (zéro risque de casser la homepage).
- Effet "wow" à la démo (click → overlay immersif).
- Place pour le panneau debug sans polluer la homepage.
- Fermable facilement (Escape, click outside) pour enchaîner les démos.

### 4.5 Retrieval + toggle LLM (RAG complet optionnel)

**Choix :** l'endpoint `/search` accepte un flag `use_llm: bool`. Si `false` (défaut), retourne uniquement le top-K produits. Si `true`, appelle **Ollama local (`qwen2.5:7b`)** par-dessus pour générer une réponse textuelle qui explique le choix des produits retournés.

**Pourquoi pas LLM par défaut :** latence (~1-3 s vs ~30 ms, inférence locale CPU/GPU), empreinte RAM (~6-8 Go chargés), et pour une barre de recherche classique le retrieval seul suffit.

**Pourquoi avoir le toggle :** argument pédagogique au weekly ("voilà ce que fait le retrieval seul, voilà ce que ça donne quand on branche un LLM par-dessus"). Le toggle doit être **visible dans le panneau debug de la modale**, pas dans l'UI de recherche principale.

---

## 5. Structure des composants

### 5.1 Dépôt `search-RAG/` (backend + scripts + catalogue)

```
search-RAG/
├── docs/
│   └── plans/
│       └── 2026-04-15-rag-search-poc-design.md   # ce doc
├── data/
│   ├── response.json              # catalogue brut (fourni)
│   ├── catalog_enriched.json      # sortie du script d'enrichissement
│   └── catalog.db                 # SQLite indexé (généré)
├── scripts/
│   ├── enrich_catalog.py          # enrichit response.json via Ollama
│   └── index_catalog.py           # embed + insert dans SQLite
├── backend/
│   ├── main.py                    # app FastAPI, routes
│   ├── embedder.py                # singleton modèle e5-multilingual
│   ├── db.py                      # connexion sqlite-vec, fonctions search
│   ├── llm.py                     # appel Ollama pour la génération (toggle)
│   ├── models.py                  # Pydantic schemas
│   └── requirements.txt
├── tests/
│   ├── conftest.py                # fixtures (embedder, db)
│   ├── test_enrichment.py         # vérifie structure enrichment
│   └── test_search_quality.py     # les 10 requêtes d'acceptation
├── .env.example
└── README.md
```

### 5.2 Modifications dans `picta-print/` (branche `poc/rag-search`)

```
apps/picta-print/
├── app/[locale]/(Shop)/(HomePage)/
│   ├── page.tsx                   # modifié : injecte <SearchBarHero />
│   └── _poc/                      # nouveau dossier, isolé
│       ├── SearchBarHero.tsx
│       ├── SearchResultsModal.tsx
│       ├── DebugPanel.tsx
│       ├── ProductResultCard.tsx
│       ├── useSearchQuery.ts      # wrapper TanStack Query
│       └── lib/
│           ├── api.ts             # fetch vers localhost:8000
│           └── types.ts           # types partagés avec le backend
└── .env.local                     # NEXT_PUBLIC_RAG_API_URL=http://localhost:8000
```

**Règle d'or :** tout ce qui est POC vit dans `_poc/` sauf la modif unique de `page.tsx`. Au retrait du POC, on supprime `_poc/` + on révertit `page.tsx`. Zéro collatéral.

---

## 6. Modèle de données

### 6.1 Fiche produit enrichie (output de `enrich_catalog.py`)

```json
{
  "id": "canvas_11x14",
  "name": "Canvas 11x14",
  "short_name": "11x14",
  "price_usd": 39.99,
  "specs": {
    "size_min_inches": 11.0,
    "size_max_inches": 14.0,
    "dpi_min": 130,
    "dpi_max": 300,
    "orientations": ["portrait", "landscape"],
    "edit_mode": "SIMPLE",
    "page_count": 1
  },
  "enriched": {
    "ideal_for": [
      "wall decoration in living rooms",
      "gifting a framed memory",
      "displaying a wedding or family portrait",
      "home office decor"
    ],
    "avoid_if": [
      "user wants something portable or small",
      "photo quality is very low (blurry, low-light phone)",
      "user needs rapid in-store pickup"
    ],
    "semantic_keywords": [
      "wall art", "home decor", "living room", "bedroom",
      "canvas print", "gallery wrap", "gift", "wedding",
      "family portrait", "modern decor", "statement piece"
    ],
    "context_phrases": [
      "I want something to hang on my wall",
      "I need a nice gift for my parents' anniversary",
      "looking for wall art for my new apartment",
      "canvas print of my wedding photo"
    ]
  },
  "searchable_text": "Canvas 11x14 | wall decoration in living rooms ... | wall art home decor ... | I want something to hang on my wall ..."
}
```

**Note :** les listes `enriched.*` sont **en anglais** (langue native du catalogue Walgreens/CVS). Le modèle d'embedding multilingue fait le pont avec les queries françaises.

### 6.2 Schéma SQLite

```sql
-- Table principale (données lisibles)
CREATE TABLE products (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    price_usd REAL,
    specs_json TEXT,        -- JSON des specs techniques
    enriched_json TEXT,     -- JSON de l'enrichissement
    searchable_text TEXT    -- texte envoyé à l'embedder
);

-- Table vectorielle (sqlite-vec)
CREATE VIRTUAL TABLE products_vec USING vec0(
    product_id TEXT PRIMARY KEY,
    embedding FLOAT[384]
);
```

**Pattern de requête (Python) :**
```python
cursor.execute("""
    SELECT p.id, p.name, p.price_usd, p.specs_json, p.enriched_json,
           v.distance
    FROM products_vec v
    JOIN products p ON p.id = v.product_id
    WHERE v.embedding MATCH ?
      AND k = ?
    ORDER BY v.distance
""", (query_embedding_bytes, top_k))
```

---

## 7. Prompt d'enrichissement

```python
ENRICHMENT_PROMPT = """You are an expert in photo printing e-commerce.
Here is a raw product from a photo printing catalog:

{fiche}

Enrich it with realistic semantic metadata that customers would use when shopping.
Add an "enriched" object with these exact fields:

- "ideal_for": list of 4-6 typical use cases in natural customer language
- "avoid_if": list of 2-3 cases where this product is not a good fit
- "semantic_keywords": list of 10-15 keywords a customer might search
- "context_phrases": list of 3-4 exact phrases a customer could say or type

Rules:
- Use natural customer language, NOT technical jargon
- Include photo quality considerations (blurry, sharp, low-light, HDR, smartphone, DSLR...)
- Include usage contexts (gift, album, decoration, quick print, wedding, Instagram...)
- Include recipient context (myself, family, kids, grandparents, partner...)
- Cover multiple dimensions: occasion, style, format, material, recipient
- Infer product characteristics from the name (wood_panel → wooden/natural style,
  metal_panel → industrial/modern, mouse_pad → desk accessory, etc.)

Output ONLY the enriched JSON object (the "enriched" field contents), without markdown fences, without comments.
"""
```

**Modèle :** `qwen2.5:7b` via Ollama local (API REST `http://localhost:11434/api/chat`). Température 0.3, `num_predict=800`.
**Coût :** 0 $. Latence ~1-3 s/fiche sur Mac Apple Silicon, total ~1-2 min pour les 50 produits.
**Idempotence :** le script relit `catalog_enriched.json` si présent et ne réenrichit que les produits manquants (flag `--force` pour tout refaire).

---

## 8. API Contract

### `POST /search`

**Request :**
```json
{
  "query": "photo floue de vacances",
  "top_k": 6,
  "use_llm": false
}
```

**Response :**
```json
{
  "products": [
    {
      "id": "print_4x6",
      "name": "Print 4x6",
      "price_usd": 0.29,
      "specs": { ... },
      "enriched": { ... },
      "similarity": 0.82
    },
    { ... }
  ],
  "llm_response": null,
  "timings": {
    "embedding_ms": 12.3,
    "search_ms": 1.8,
    "llm_ms": null,
    "total_ms": 14.1
  },
  "query_embedding_preview": [0.012, -0.034, 0.091, "..."]
}
```

Si `use_llm: true`, `llm_response` est peuplé avec un texte court (~3-5 phrases) généré par Claude Haiku qui explique les recommandations. Le prompt de génération reçoit la query + les top-K fiches enrichies.

### `GET /health`
Simple `{"status": "ok", "products_indexed": 50}` pour vérification rapide.

### `GET /debug/product/{id}` (optionnel, pour le panneau debug)
Retourne la fiche enrichie complète + son embedding. Utile pour la démo tech.

**CORS :** `allow_origins=["http://localhost:1234"]`.

---

## 9. Critères d'acceptation (tests pytest)

La qualité du POC est validée par cette suite. Si tout passe, le POC est prêt pour le weekly.

### Structure des tests

Chaque test vérifie que **le produit attendu est dans le top-K** pour une query donnée. On accepte `top_k=6` pour laisser de la marge.

```python
# tests/test_search_quality.py

import pytest

ACCEPTANCE_CASES = [
    # Dimension 1 — Intention d'usage vague
    ("un truc pour décorer mon salon", ["canvas_11x14", "framed_canvas_11x14", "poster_16x20"]),
    ("something to put on my fridge", ["framed_magnet_4x4", "framed_magnet_4x6"]),

    # Dimension 2 — Qualité photo / contrainte technique
    ("photo floue prise au smartphone", ["print_4x6", "print_4x4", "print_2x3"]),
    ("high resolution photo for a big print", ["poster_20x30", "poster_24x36", "canvas_16x20"]),

    # Dimension 3 — Destinataire / cadeau
    ("cadeau pour ma grand-mère", ["framed_canvas_8x10", "framed_canvas_11x14"]),
    ("gift for my mom's birthday", ["framed_canvas_8x10", "canvas_11x14"]),

    # Dimension 4 — Contrainte géométrique
    ("quelque chose de carré", ["canvas_12x12", "print_4x4", "print_8x8"]),
    ("square format for Instagram photos", ["print_4x4", "print_8x8", "canvas_12x12"]),

    # Dimension 5 — Matière / style
    ("rendu naturel style bois", ["wood_panel_5x7", "wood_panel_8x10", "bamboo_panel_8x10"]),
    ("industrial metal look", ["metal_panel_11x14"]),

    # Dimension 6 — Contexte business
    ("mouse pad with my dog's photo", ["mouse_pad_9x7.75"]),
    ("banderole pour un anniversaire", ["banner_2x6", "banner_2x8", "adhesive_banner_2x6"]),
]


@pytest.mark.parametrize("query,expected_ids", ACCEPTANCE_CASES)
def test_semantic_search_relevance(search_client, query, expected_ids):
    """Pour chaque query, au moins UN des IDs attendus doit être dans le top-6."""
    response = search_client.post("/search", json={"query": query, "top_k": 6})
    assert response.status_code == 200
    returned_ids = [p["id"] for p in response.json()["products"]]
    overlap = set(returned_ids) & set(expected_ids)
    assert overlap, (
        f"Query '{query}' returned {returned_ids}, expected at least one of {expected_ids}"
    )


@pytest.mark.parametrize("query,expected_ids", ACCEPTANCE_CASES)
def test_top_1_or_2_match(search_client, query, expected_ids):
    """Test plus strict : au moins un ID attendu dans le top-2 (vérifie la qualité du ranking)."""
    response = search_client.post("/search", json={"query": query, "top_k": 2})
    returned_ids = [p["id"] for p in response.json()["products"]]
    overlap = set(returned_ids) & set(expected_ids)
    assert overlap, (
        f"Query '{query}' top-2 was {returned_ids}, expected at least one of {expected_ids}"
    )
```

**Stratégie d'itération :** si un test échoue, on itère **le prompt d'enrichissement** (pas le retriever). La qualité vient à 80% des données indexées.

### Tests additionnels (non-bloquants mais utiles)

- `test_health_endpoint` : `/health` répond `200` avec 50 produits indexés.
- `test_latency_budget` : `total_ms < 100` sans LLM (retrieval pur).
- `test_llm_toggle` : `use_llm: true` retourne un `llm_response` non vide.
- `test_bilingual_consistency` : query FR et EN de même intention retournent overlap ≥ 2 produits en commun.

---

## 10. Ordre de construction

**Séquentiel, chaque étape valide la précédente.**

### Étape 0 — Prérequis (15 min)

1. **`search-RAG/` reste un dossier local non versionné** (pas de `git init`). Toute la structure (`backend/`, `scripts/`, `tests/`, `data/`) est créée manuellement.
2. **`web-apps` : stash des modifs en cours** avant de toucher au worktree : `git stash push -u -m "wip avant poc rag"`.
3. **Worktree picta-print depuis `main`** : `git worktree add .worktrees/poc-rag-search -b poc/rag-search main`, puis `cd .worktrees/poc-rag-search && pnpm install`.
4. **Python 3.11 via uv** dans `search-RAG/` : `uv venv --python 3.11`, activer `.venv`.
5. **Ollama local** pour étapes 2 et 6. Install : `brew install ollama && brew services start ollama`, puis `ollama pull qwen2.5:7b` (~4,7 Go, one-shot). Après le pull, tout le POC tourne hors-ligne : aucune clé API, aucun coût, aucun appel externe.

### Étape 1 — Setup backend (1h)
1. Créer `backend/requirements.txt` (fastapi, uvicorn, sqlite-vec, sentence-transformers, ollama, pydantic, python-dotenv).
2. Installer via `uv pip install -r backend/requirements.txt` dans le venv 3.11 créé en étape 0.
3. Lancer une inférence `intfloat/multilingual-e5-small` dans un REPL pour confirmer le download (~470 Mo) et la latence CPU.
4. Bootstrap `main.py` avec `/health`, tester `curl localhost:8000/health`.

### Étape 2 — Enrichissement catalogue (1h)

> **Exécuté une seule fois en amont** via Ollama local (`qwen2.5:7b`). Le résultat `catalog_enriched.json` est conservé localement et sert d'input fixe à l'étape 3. Ne plus relancer sauf itération volontaire du prompt.

1. Créer `scripts/enrich_catalog.py` avec le prompt §7.
2. Lancer sur les 50 produits → `data/catalog_enriched.json`.
3. Relire 3-4 fiches au hasard, valider la cohérence des `enriched.*`. Si pourri, itérer le prompt.

### Étape 3 — Indexation + recherche (1h)
1. Créer `scripts/index_catalog.py` : lit `catalog_enriched.json`, embed, insert dans `data/catalog.db`.
2. Implémenter `/search` dans `backend/main.py` (sans LLM pour commencer).
3. Tester 3-4 queries manuellement via `curl`, valider que c'est cohérent.

### Étape 4 — Suite pytest (30 min)
1. Créer `tests/test_search_quality.py` avec les 12 cas du §9.
2. Lancer `pytest`. Si < 100% passent, itérer le prompt d'enrichissement (étape 2) puis réindexer (étape 3).
3. On ne continue vers le front que si tous les tests passent.

### Étape 5 — Branche picta-print + UI (2h)

> Le worktree `poc/rag-search` a été créé en étape 0 dans `.worktrees/poc-rag-search`. Tout le front vit dedans.

1. Dans `.worktrees/poc-rag-search`, créer `apps/picta-print/app/[locale]/(Shop)/(HomePage)/_poc/` avec `SearchBarHero`, `SearchResultsModal`, `DebugPanel`, `ProductResultCard`.
2. Injecter `<SearchBarHero />` dans `page.tsx` de la homepage.
3. Ajouter `NEXT_PUBLIC_RAG_API_URL=http://localhost:8000` dans `.env.local`.
4. `pnpm dev --filter @web-apps/picta-print` → tester les queries sur `localhost:1234`.

### Étape 6 — Toggle LLM (45 min)
1. Créer `backend/llm.py` avec un prompt de génération (reçoit query + top-K produits, répond en 3-5 phrases en FR ou EN selon la langue détectée dans la query).
2. Brancher `use_llm` dans `/search`.
3. Ajouter le toggle dans `DebugPanel` côté front.

### Étape 7 — Polish + répétition de démo (45 min)
1. Lancer les 12 requêtes de démo en conditions réelles (front + back up).
2. Identifier les résultats "moyens" et affiner le prompt d'enrichissement si utile.
3. Screenshot/screen record des 5-6 meilleurs cas pour backup présentation.

**Budget total réaliste :** ~7h de travail effectif. Étalable sur 2 demi-journées.

---

## 11. Variables d'environnement & commandes

### `search-RAG/.env`
```
OLLAMA_HOST=http://localhost:11434
CATALOG_DB_PATH=./data/catalog.db
CATALOG_ENRICHED_PATH=./data/catalog_enriched.json
EMBEDDING_MODEL=intfloat/multilingual-e5-small
LLM_MODEL=qwen2.5:7b
```

### `picta-print/.env.local`
```
NEXT_PUBLIC_RAG_API_URL=http://localhost:8000
```

### Commandes de lancement démo

```bash
# Terminal 1 — backend
cd ~/Documents/projects/search-RAG
source .venv/bin/activate
uvicorn backend.main:app --reload --port 8000

# Terminal 2 — frontend (dans le worktree)
cd ~/Documents/web-apps/.worktrees/poc-rag-search
pnpm dev --filter @web-apps/picta-print   # lance sur :1234

# URLs
# - App : http://localhost:1234
# - API : http://localhost:8000
# - Swagger : http://localhost:8000/docs
```

### Re-indexation après changement du prompt d'enrichissement

```bash
python scripts/enrich_catalog.py --force           # re-génère catalog_enriched.json
python scripts/index_catalog.py                    # re-embed + ré-insert dans SQLite
pytest tests/test_search_quality.py -v            # revalide la qualité
```

---

## 12. Annexes

### 12.1 Refactor SQLite → pgvector (quand on passe en prod)

Le code de retrieval est isolé dans `backend/db.py`. La migration consiste à :

1. Remplacer `sqlite3` par `psycopg2` (ou asyncpg) dans `db.py`.
2. Remplacer le schéma `products_vec USING vec0(...)` par `CREATE TABLE products (... embedding vector(384))` + index ivfflat.
3. Remplacer la syntaxe de recherche :
   ```python
   # sqlite-vec
   "WHERE v.embedding MATCH ? AND k = ?"
   # pgvector
   "ORDER BY embedding <=> %s::vector LIMIT %s"
   ```
4. Adapter la connexion (pool, retry) aux standards GCP Cloud SQL.

Tout le reste (embedder, endpoints FastAPI, tests pytest, front) est inchangé.

### 12.2 Dimensions manquantes pour un vrai produit prod

Ce que le POC **ne couvre pas volontairement** mais qui existerait en prod :

- **Filtres explicites** (prix, format, retailer) combinés au sémantique (hybrid search).
- **Re-ranking** après retrieval avec un modèle cross-encoder (précision ++ à latence +).
- **Typo tolerance** native du modèle sémantique (déjà présent, mais non testé explicitement).
- **Multi-partner** (Walgreens vs CVS) : absent du catalogue actuel, serait un filtre ajouté.
- **Stock/disponibilité temps réel** : le POC indexe le catalogue statique.

### 12.3 Liens utiles

- `sqlite-vec` : <https://github.com/asg017/sqlite-vec>
- `intfloat/multilingual-e5-small` : <https://huggingface.co/intfloat/multilingual-e5-small>
- `sentence-transformers` : <https://www.sbert.net/>
- pgvector sur GCP Cloud SQL : <https://cloud.google.com/sql/docs/postgres/extensions#pgvector>
- FastAPI : <https://fastapi.tiangolo.com/>

---

## 13. Risques connus & mitigations

| Risque | Probabilité | Mitigation |
|---|---|---|
| Enrichissement qwen2.5 pauvre sur certaines categories (adhesive, banner…) | Moyenne | Itérer le prompt avec few-shot examples, fallback `llama3.1:8b` ou bump `qwen2.5:14b` si la RAM suit |
| Queries françaises mal comprises par e5 | Faible | Fallback sur `paraphrase-multilingual-MiniLM-L12-v2` si échec sur tests FR |
| Latence e5 sur CPU Mac >100ms | Faible | Modèle small déjà optimisé, bench attendu ~15-30ms par query |
| Conflit sur `page.tsx` de la homepage | Faible | Branche isolée, revert facile, modif à un seul endroit |
| Install `sqlite-vec` échoue sur macOS | Très faible | Fournit wheels préco-compilés, fallback possible sur `chromadb` embedded |
| Ollama non démarré ou modèle non pullé au runtime | Faible | `/health` backend ping Ollama + liste les modèles présents, log explicite si manquant |

---

## 14. Décisions explicitement reportées (YAGNI)

Pas dans le POC, à considérer pour v2 si le POC convainc :

- Filtres combinés (sémantique + prix + retailer).
- Analytics des queries (quel terme cherche-t-on le plus).
- Cache des embeddings de queries fréquentes.
- Déploiement (Docker compose, Cloud Run, etc.).
- Authentification sur l'API RAG.
- A/B test keyword search vs sémantique.
- Suggestion de queries / autocomplete.
- Multi-catalog (Walgreens vs CVS vs autres).

---

## 15. Pour aller plus loin (roadmap post-demo)

Améliorations concrètes identifiées pendant la construction du POC. Classées par impact démo / effort.

### 15.1 Streaming du G (Generation) en SSE — le vrai "wow effect"

**État actuel :** le `G` du RAG n'est exécuté **que** sur demande (toggle `use_llm`) parce qu'il coûte ~1 s et rendrait la searchbar inutilisable si activé par défaut.

**Cible :** garder le `G` ON par défaut mais en le **streamant en parallèle** du retrieval.
- Backend : convertir `POST /search` en Server-Sent Events.
  1. Flush immédiat du JSON des produits dès que le retrieval est fini (~500 ms).
  2. Stream les tokens du LLM (`client.chat(..., stream=True)`) en événements `token` au fur et à mesure.
- Frontend : remplacer `fetch` + `await json()` par un streaming reader (`response.body.getReader()` ou `EventSource`). Le state `products` se met à jour en une fois, le state `llmResponse` se met à jour par chunks.

**Effet perçu :**
- T=500 ms : cards visibles (user peut scanner)
- T=500-1500 ms : texte LLM apparaît mot à mot dans l'encadré "Explication" (style ChatGPT / Perplexity)

**Impact :** très élevé (c'est le move signature d'un RAG moderne), effort moyen (~2 h).

### 15.2 Raccourci clavier ⌘K / Ctrl-K

Focus la search bar de partout. Standard Linear / Vercel / Notion / Algolia. Implémentation : `useEffect` global qui écoute `keydown` avec `event.metaKey && event.key === 'k'`.

**Impact :** perception pro, effort 10 min.

### 15.3 Skeleton loaders au premier fetch

Remplacer le gros loader central par 6 cards grisées qui pulsent (même layout que les vraies cards). Transition smooth quand les données arrivent. Bibliothèque : juste Tailwind `animate-pulse`.

**Impact :** perception pro, effort 15 min.

### 15.4 Cache des réponses côté client

Passer de `useMutation` à `useQuery` avec `queryKey: ['rag-search', query, flags]` → re-taper une query = latence 0 ms (cache TanStack Query). Utile pendant une démo où on enchaîne plusieurs queries et où on revient en arrière.

**Impact :** moyen (confort démo), effort 15 min.

### 15.5 Historique des recherches récentes

Au focus de la search bar, afficher les 3-5 dernières queries de la session (localStorage). Cliquable → re-run. Utile en live demo pour reproduire rapidement un cas.

**Impact :** moyen, effort 30 min.

### 15.6 Examples auto-cyclantes sur le hero

Les 6 chips d'exemples changent toutes les 3-4 s (fade in/out) pour montrer la breadth de couverture sémantique sans que l'utilisateur scroll ou réfléchisse aux variantes.

**Impact :** moyen (narratif démo), effort 20 min.

### 15.7 Animation staggered des cards à l'ouverture

Chaque card apparaît avec 50 ms de délai sur la précédente (framer-motion `variants` + `staggerChildren`). Sensation premium.

**Impact :** faible mais joli, effort 15 min.

### 15.8 Dictée vocale (Web Speech API)

Bouton 🎤 dans la search bar → l'utilisateur parle, le texte apparaît en direct dans le champ, submit auto à la fin de la phrase. API native `window.SpeechRecognition`, pas de lib.

**Impact :** fort en démo live (effet "parler à l'app"), effort 30 min. Gimmick mais mémorable.

### 15.9 Mode comparaison A/B keyword vs sémantique

Colonne gauche : résultats d'un `LIKE %query%` sur `name` et `searchable_text`. Colonne droite : résultats RAG sémantique. Mettre côte à côte sur la même query démontre visuellement le delta.

**Impact :** très élevé pour un pitch pédagogique, effort 1 h.

### 15.10 Dark mode

Toggle dans le header. Le `Modal` custom + les cards passent en palette sombre. Plus lisible sur grand écran projeté.

**Impact :** moyen (esthétique projection), effort 45 min.

### 15.11 Dette technique à solder

- **Focus trap + ARIA** dans `PocModal.tsx` (abandonné en swap du DS Modal à cause du 1,2 s ENTER_DELAY). Alternative : utiliser directement `@radix-ui/react-dialog` au lieu de notre motion custom.
- **Reset propre à la fermeture de la modale** (query, toggles, mutation error).
- **Responsive mobile** : la grille `md:grid-cols-3` est OK desktop mais pas testée en < 640 px.
- **Tests Playwright** : un scénario e2e qui ouvre la homepage, submit une query connue, vérifie au moins un ID attendu dans le DOM.

### 15.12 Priorisation suggérée pour un sprint post-POC

1. **15.1 streaming** + **15.2 ⌘K** + **15.3 skeletons** = combo "perception pro" (~2,5 h)
2. **15.9 A/B keyword vs sémantique** = pitch pédagogique (~1 h)
3. **15.8 dictée vocale** = gimmick mémorable (~30 min)

Le reste se fait quand on voudra polir.

---

**Fin du design doc.**
