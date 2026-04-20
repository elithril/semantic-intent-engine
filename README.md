# RAG Search — Recherche sémantique par intention

Moteur de recherche sémantique pour un catalogue de photo printing. Comprend l'**intention** (`"un truc pour mon frigo"`, `"cadeau pour ma mère"`) plutôt que les mots-clés. FR et EN, 100 % local, zéro coût.

## Architecture

```
frontend/     Vite + React + Tailwind — landing page + modale de résultats
backend/      FastAPI — pipeline RAG (embedding → vector search → rerank → LLM)
scripts/      Enrichissement + indexation du catalogue
data/         Catalogue brut + enrichi + index SQLite
tests/        Suite d'acceptation pytest
docs/         Design doc, flow pipeline, présentation weekly
```

## Quickstart

### 1. Backend

```bash
# Python 3.11+ (via uv)
uv venv --python 3.11
source .venv/bin/activate
uv pip install -r backend/requirements.txt

# Ollama (LLM local)
brew install ollama
brew services start ollama
ollama pull qwen2.5:7b

# Enrichir + indexer le catalogue (one-shot, ~18 min)
python scripts/enrich_catalog.py
python scripts/index_catalog.py

# Lancer le backend
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

### 2. Frontend

```bash
cd frontend
pnpm install
pnpm dev    # → http://localhost:3000
```

### 3. Tester

```bash
# Health check
curl http://localhost:8000/health

# Recherche
curl -X POST http://localhost:8000/search \
  -H "Content-Type: application/json" \
  -d '{"query": "un truc pour mon frigo", "top_k": 6}'

# Tests d'acceptation
pytest tests/ -v
```

## Stack

| Composant | Technologie | Rôle |
|---|---|---|
| Embedding | `intfloat/multilingual-e5-base` (768 dim) | Texte → vecteur sémantique, bilingue FR/EN |
| Vector store | `sqlite-vec` (SQLite) | Recherche par proximité géométrique |
| Re-ranker | `BAAI/bge-reranker-v2-m3` | Affine le classement en lisant query+produit ensemble |
| LLM | `qwen2.5:7b` via Ollama | Enrichissement offline + explication online (toggle) |
| Intent boost | Règles déterministes FR/EN | Détecte "frigo", "salon", "cadeau"... → boost/malus sur les specs |
| Backend | FastAPI + Python | Pipeline + API REST |
| Frontend | Vite + React 19 + Tailwind 4 | Landing page + modale immersive |

## Docs

- [Design doc complet](docs/plans/2026-04-15-rag-search-poc-design.md)
- [Présentation weekly](docs/weekly-presentation.md)
- [Flow pipeline détaillé](docs/flow-pipeline.md)
