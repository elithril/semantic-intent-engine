# Flow de recherche — du clic au résultat

**Date :** 2026-04-16
**Contexte :** POC RAG search pour picta-print

---

## Vue d'ensemble

```
┌────────────────┐     POST /search      ┌────────────────────────────────────────┐
│  picta-print   │ ──────────────────────>│              Backend RAG               │
│  (Next.js)     │                        │                                        │
│                │                        │  1. Embedding query         (~30 ms)   │
│  SearchBarHero │                        │  2. Vector search top-30    (~5 ms)    │
│  ↓ bouton      │                        │  3. Intent boost            (~1 ms)    │
│  ↓ spinner     │                        │  4. Shortlist top-12        (~0 ms)    │
│  ↓             │                        │  5. Cross-encoder rerank    (~500 ms)  │
│                │     JSON response      │  6. Score final + tri       (~0 ms)    │
│  Modal s'ouvre │ <──────────────────────│  7. LLM generation (opt.)   (~1 s)     │
│  Cards         │                        │                                        │
└────────────────┘                        └────────────────────────────────────────┘
                                                        │         │
                                                        ▼         ▼
                                                ┌──────────┐ ┌──────────┐
                                                │sqlite-vec│ │  Ollama  │
                                                │catalog.db│ │qwen2.5:7b│
                                                └──────────┘ └──────────┘
```

---

## Côté front (Next.js)

### Click "Chercher"

`SearchBarHero` intercepte le submit :
- Met le bouton en état **"Recherche…"** (spinner + disabled).
- Fire `mutation.mutate()` → `POST http://localhost:8000/search` avec le body :

```json
{
  "query": "un truc pour mon frigo",
  "top_k": 9,
  "use_llm": false,
  "use_llm_expansion": false
}
```

Le front est maintenant en attente. La modale **ne s'ouvre pas encore** — elle attend la réponse.

---

## Côté backend (FastAPI) — pipeline séquentiel

### Étape 1 — Embedding de la query (~30 ms)

La phrase `"un truc pour mon frigo"` est passée dans le modèle **e5-base** (multilingual, 278 M params).

Comment ça marche :
- Le texte est préfixé automatiquement : `"query: un truc pour mon frigo"` (convention du modèle e5).
- Le modèle fait un forward pass (calcul matriciel sur les 768 neurones de sortie).
- Résultat : un **vecteur de 768 nombres** — la "coordonnée sémantique" de cette phrase.

```
Input:  "query: un truc pour mon frigo"
Output: [0.012, -0.034, 0.091, 0.055, -0.078, ..., 0.023]  (768 dimensions)
```

Ce vecteur est **normalisé** (longueur = 1) pour que la comparaison par distance cosine soit directe.

### Étape 2 — Recherche vectorielle top-30 (~5 ms)

SQLite ouvre `data/catalog.db` qui contient les **52 vecteurs pré-calculés** (un par produit, calculés au moment de l'indexation).

La requête SQL utilise l'extension `sqlite-vec` :

```sql
SELECT p.id, p.name, p.price_usd, ..., v.distance
FROM products_vec v
JOIN products p ON p.id = v.product_id
WHERE v.embedding MATCH ?    -- le vecteur de la query
  AND k = 30                 -- retourne les 30 plus proches
ORDER BY v.distance
```

**Distance cosine** : mesure la proximité géométrique entre deux vecteurs. Si deux vecteurs pointent dans la même direction, leur distance cosine est ~0 (très proches). Si perpendiculaires, ~1. Si opposés, ~2.

Résultat : 30 produits avec leur score de proximité (`similarity = 1 - distance`).

### Étape 3 — Intent boost (~1 ms)

`backend/intent.py` parse la query en FR/EN avec des **règles simples (regex)** pour détecter 9 signaux :

```
Query: "un truc pour mon frigo"
          └── match "frigo" dans FRIDGE_HINTS
              → wants_fridge = true
```

Pour chaque produit des 30 candidats, un bonus/malus est calculé selon les specs :

| Produit | Archetype | `wants_fridge` boost |
|---|---|---|
| `framed_magnet_4x4` | magnet | **+0.20** (archetype = magnet, match parfait) |
| `canvas_16x20` | wall_art | **-0.05** (un canvas n'est pas pour le frigo) |
| `banner_2x8` | banner | **-0.05** (un banner n'est pas pour le frigo) |
| `mouse_pad_9x7.75` | desk | **0.00** (neutre) |

Le boost est ajouté au score de similarité : `boosted_sim = similarity + intent_boost`.

### Étape 4 — Shortlist top-12 (~0 ms)

On trie les 30 candidats par `boosted_sim` (descendant). On garde les **12 premiers**. Les 18 restants sont éliminés pour économiser du temps au cross-encoder.

```
Avant shortlist (30 candidats, triés par boosted_sim) :
 1. framed_magnet_4x4   sim=0.80 + boost=+0.20 = 1.00
 2. framed_magnet_4x6   sim=0.79 + boost=+0.20 = 0.99
 3. retro_print_4x6     sim=0.78 + boost=0.00  = 0.78
 ...
12. canvas_8x10          sim=0.75 + boost=-0.05 = 0.70
──────── coupure ────────
13-30 : éliminés
```

### Étape 5 — Cross-encoder re-ranking (~300-500 ms)

C'est l'étape la plus lourde et la plus précise. Le modèle **bge-reranker-v2-m3** (570 Mo) relit chaque paire `(query, produit)` **côte à côte** dans un seul forward pass.

**Différence fondamentale avec l'embedding (étape 1) :**
- L'embedder lit la query et le produit **séparément** → les encode en vecteurs → compare les vecteurs. Rapide mais approximatif.
- Le cross-encoder lit les deux textes **ensemble** dans le même calcul → il capte les interactions fines (ex : "frigo" dans la query + "fridge, kitchen, aimant" dans la fiche = match fort). Plus lent mais beaucoup plus précis.

```
Paire 1: ("un truc pour mon frigo", "Framed Magnet 4x4 Framed Magnet 4x4 Framed Magnet 4x4 | small ... fridge kitchen aimant ...")
→ rerank_score = 0.007

Paire 2: ("un truc pour mon frigo", "Framed Magnet 4x6 Framed Magnet 4x6 Framed Magnet 4x6 | small ... fridge kitchen aimant ...")
→ rerank_score = 0.006

Paire 3: ("un truc pour mon frigo", "Retro Print 4x6 ... vintage wallet album photo ...")
→ rerank_score = 0.002

... (12 paires au total, ~40 ms par paire)
```

### Étape 6 — Score final + tri (~0 ms)

Le score final combine le rerank et le boost :

```
final_score = rerank_score + intent_boost
```

Tri descendant, on garde le top-K demandé par le front (9 par défaut) :

```
 1. framed_magnet_4x4   final=0.207  (rerank=0.007 + boost=+0.200)
 2. framed_magnet_4x6   final=0.206  (rerank=0.006 + boost=+0.200)
 3. retro_print_4x6     final=0.007  (rerank=0.007 + boost=0.000)
 ... (les autres très bas → masqués par le front si < 0.05)
```

### Étape 7 (optionnelle) — LLM Generation (+~1 s)

Exécutée **uniquement** si `use_llm: true` dans la requête.

On envoie à **qwen2.5:7b** (via Ollama local) :

```
System: "Tu es un assistant photo printing. Le client a cherché [query].
         Voici les top-3 produits trouvés : [noms + prix + ideal_for].
         Rédige 3-4 phrases en français expliquant pourquoi ces produits matchent."

User: "Query: un truc pour mon frigo
       Top: Framed Magnet 4x4 ($9.99) — ideal for: fridge photo, small gift...
            Framed Magnet 4x6 ($11.99) — ideal for: kitchen magnet, quick gift..."
```

Qwen retourne ~3-4 phrases :
> « Les Framed Magnets sont parfaits pour votre frigo — ils sont spécifiquement conçus pour être aimantés et leur petit format s'intègre naturellement dans une cuisine. Le 4x4 est idéal pour une photo carrée type Instagram, le 4x6 pour un format classique. »

### Réponse JSON envoyée au front

```json
{
  "products": [
    {
      "id": "framed_magnet_4x4",
      "name": "Framed Magnet 4x4",
      "price_usd": 9.99,
      "image_url": "https://storage.googleapis.com/...",
      "similarity": 0.80,
      "intent_boost": 0.200,
      "rerank_score": 0.007,
      "final_score": 0.207,
      "enriched": { "ideal_for": [...], "rooms_or_locations": ["fridge", "kitchen", ...], ... },
      "specs": { "size_min_inches": 4.0, ... }
    },
    ...
  ],
  "llm_response": null,
  "timings": {
    "embedding_ms": 30.5,
    "search_ms": 4.8,
    "rerank_ms": 458.2,
    "expansion_ms": null,
    "llm_ms": null,
    "total_ms": 497.1
  },
  "intent": {
    "wants_fridge": true,
    "wants_high_quality": false,
    "wants_wall": false,
    ...
  },
  "expanded_facets": null,
  "query_embedding_preview": [0.012, -0.034, 0.091, 0.055, -0.078]
}
```

---

## Retour côté front

### Réception de la réponse

1. **`onSuccess`** dans `SearchBarHero` :
   - `setLastResponse(data)` — stocke la réponse.
   - `setModalOpen(true)` — déclenche l'ouverture de la modale.

2. **`PocModal`** s'anime (200 ms fade + scale).

3. **`SearchResultsModal`** :
   - Filtre les produits : masque ceux avec `final_score < 0.05` (en-dessous du seuil de pertinence).
   - Calcule le **match % relatif** (100% = meilleur du set, les autres en proportion).
   - Affiche la grille de cards avec images locales (depuis le repo web-apps) ou CDN (fallback).

4. **260 ms après** `onSettled` : `setLoadingReason(null)` → bouton "Chercher" redevient actif (la modale est déjà pleinement visible).

---

## Timeline complète

```
T = 0 ms        Click "Chercher"
                 ↓ bouton passe en "Recherche…" (spinner)
                 ↓ POST /search envoyé au backend

T = 30 ms        Embedding query terminé (e5-base forward pass)

T = 35 ms        Vector search terminé (sqlite-vec, 52 produits comparés)

T = 36 ms        Intent boost calculé + shortlist 12 candidats

T = ~500 ms      Cross-encoder re-ranking terminé (12 paires)
                 Score final calculé, JSON construit

T = ~500 ms      Réponse arrive au front
                 ↓ onSuccess → setLastResponse + setModalOpen(true)

T = ~500 ms      PocModal commence son animation d'ouverture (200 ms)

T = ~700 ms      Modal pleinement visible, cards affichées avec images

T = ~760 ms      setLoadingReason(null) → bouton "Chercher" redevient actif

                 ─── Si use_llm était activé ───

T = ~500 ms      En parallèle du retour front : LLM generation lancée
T = ~1500 ms     Réponse LLM reçue, texte affiché dans l'encadré bleu
```

---

## Variante : avec décomposition de la requête (toggle activé)

Si `use_llm_expansion: true`, une étape supplémentaire se glisse **avant** tout le reste :

```
T = 0 ms         Click "Chercher" (avec toggle activé)
                  ↓ POST /search { use_llm_expansion: true }

T = 0-1000 ms    LLM expansion : qwen casse la query en 3 facettes
                  "décorer salon design moderne" →
                    ["décoration murale salon",
                     "photos haute qualité grand format",
                     "style moderne design élégant"]

T = 1000 ms      Chaque facette est embeddée séparément (3 × ~30 ms)
T = 1100 ms      3 recherches vectorielles top-30 (3 × ~5 ms)
T = 1100 ms      Fusion des 3 listes via RRF (Reciprocal Rank Fusion)
T = 1100 ms      Intent boost + shortlist 12
T = ~1600 ms     Cross-encoder rerank sur les 12 candidats
T = ~1600 ms     Réponse envoyée au front

                  Total : ~1.5 s (vs ~500 ms sans expansion)
```

L'expansion est utile pour les **queries longues et multi-intent** où un seul embedding peut noyer certains aspects. Pour les queries courtes (« frigo »), le retrieval direct est déjà optimal.

---

## Résumé des temps par étape

| Étape | Rôle | Latence | Toujours exécuté ? |
|---|---|---|---|
| Embedding query | Texte → 768 nombres | ~30 ms | Oui |
| Vector search | Trouver les 30 plus proches | ~5 ms | Oui |
| Intent boost | Règles FR/EN sur les specs | ~1 ms | Oui |
| Shortlist | Garder le top-12 | ~0 ms | Oui |
| Cross-encoder | Relire query+produit ensemble | ~300-500 ms | Oui |
| **Total pipeline** | | **~500 ms** | |
| LLM generation | Explication en français | ~1 s | Toggle opt-in |
| LLM expansion | Casser en 3 facettes | ~1 s | Toggle opt-in |
