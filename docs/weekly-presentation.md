# Recherche sémantique pour picta-print — Présentation weekly

**Date :** 2026-04-15
**Auteur :** Nicolas Dolphens
**Durée démo estimée :** 10 min + Q&A

---

## TL;DR

> Le catalogue picta-print n'a **pas de searchbar** et continue de grandir. Pour trouver un produit, le client **scrolle** — donc risque de passer à côté. J'ai construit un POC de recherche qui **comprend l'intention** (pas seulement les mots-clés) : tape *« un truc pour mon frigo »* ou *« cadeau pour ma mère »* sur la homepage, le moteur remonte les bons produits en ~500 ms, en **FR et EN indifféremment**. Tout tourne en local, zéro API externe, zéro coût.

---

## 1. Le problème

### Aujourd'hui
- **Pas de searchbar** sur picta-print.
- Le catalogue grandit (52 produits au moment de ce POC, plus à venir).
- Pour trouver un produit, le client **scrolle la homepage** — s'il ne voit pas ce qu'il cherche au premier œil, il repart.
- Même avec une searchbar "classique" (qui matche les mots-clés), le problème reste : un client ne sait pas qu'il doit taper *« canvas 11x14 »*, il pense *« un truc déco pour mon salon »*.

### L'opportunité
Une barre de recherche qui comprend le **sens** d'une phrase, pas seulement les mots. Elle accepte :
- Du langage naturel : *« un cadeau pour ma grand-mère »* → remonte des framed canvas, bamboo panels, magnets.
- Du FR et de l'EN indifféremment : *« my dog's photo for my desk »* → remonte le mouse pad.
- Des intentions vagues : *« quelque chose de carré pour Instagram »* → remonte les prints carrés.

---

## 2. Comment on "lie les mots" au modèle — le point clé à comprendre

C'est le cœur du POC. Les modèles d'IA ne manipulent pas directement du texte, ils manipulent **des nombres**. L'idée fondamentale :

> On transforme chaque phrase (query ou fiche produit) en une **liste de ~768 nombres**. Cette liste, c'est la « **coordonnée sémantique** » de la phrase dans un espace géométrique.

**Analogie** : imagine un immense GPS où chaque mot ou phrase a une coordonnée. Deux phrases de **sens proche** ont des **coordonnées proches**, même si elles n'ont aucun mot en commun. `"aimant pour le frigo"` et `"framed magnet for the fridge"` atterrissent **au même endroit** sur ce GPS — malgré la barrière de langue. C'est le rôle du **modèle d'embedding** : convertir le texte en coordonnées sémantiques.

**Conséquence pratique** : quand le client tape une query, on la convertit en coordonnées. On cherche ensuite les produits dont la fiche a les coordonnées les plus **proches géométriquement** de la query. C'est ce qu'on appelle une **recherche vectorielle** (vector search). Pas de matching littéral — que du sens.

**Pour que ça marche bien, il faut nourrir le modèle.** Les fiches produit brutes sont techniques (`canvas_11x14`, `DPI 130`, `size 11 inches`). Un modèle d'embedding ne tirera rien de ça. Il faut d'abord **enrichir** chaque fiche avec du langage naturel client : *« idéal pour décorer un salon »*, *« cadeau premium pour un mariage »*, *« style moderne et élégant »*, etc. C'est ce que fait l'étape d'**enrichissement LLM** (voir section 4).

---

## 3. Le pipeline en 4 étapes

Quand un client tape une query :

1. **Embedding** (~30 ms) — on convertit la query en coordonnées (liste de 768 nombres).
2. **Recherche vectorielle** (~5 ms) — on trouve les 30 produits dont les coordonnées sont les plus proches. C'est rapide et approximatif.
3. **Re-ranking** (~500 ms) — un second modèle plus précis relit les **12 meilleurs candidats** en comparant la query et chaque produit **côte à côte**. Il re-classe pour mettre vraiment le meilleur en premier. C'est plus lent mais beaucoup plus précis que l'embedding seul.
4. **Explication (optionnel)** (~1 s) — si l'utilisateur active le toggle *« Expliquer avec l'IA »*, un LLM rédige 3-4 phrases en français expliquant **pourquoi ces produits** matchent son intention. C'est le G (Generation) du RAG.

**Latence totale sans l'option explication : ~500 ms**, ce qui est dans le budget d'une searchbar exploitable.

---

## 4. Ce qu'on a utilisé — et pourquoi

### Modèle d'embedding : `multilingual-e5-base`
- Convertit du texte en coordonnées (768 dimensions).
- **Multilingue** (FR/EN natif) — c'est ce qui permet à `"frigo"` et `"fridge"` de pointer au même endroit.
- Tourne sur le CPU/GPU du Mac, zéro appel externe.

### Moteur de recherche vectorielle : `sqlite-vec`
- Un simple fichier SQLite (600 Ko) avec une extension pour la recherche vectorielle.
- **Pourquoi pas Postgres + pgvector** ? Pour 52 produits, on ne veut pas d'un Docker/Postgres. L'API est identique mathématiquement — migration vers pgvector plus tard = ~30 min.

### Re-ranker : `BAAI/bge-reranker-v2-m3`
- Un second modèle qui lit la query et un produit **ensemble** (contrairement à l'embedding qui les lit séparément).
- Gros gain de précision sur les queries riches : sans lui, un print à 0,79 $ se retrouvait parmi le top-5 sur *« décorer mon salon avec du design »* — ce qui n'a pas de sens. Avec le re-ranker, uniquement des canvas et panels premium.

### LLM : `qwen2.5:7b` via Ollama
- Modèle open-source, **100 % local** (4,7 Go téléchargés une fois).
- Deux usages :
  - **Enrichissement offline** : on lui demande, pour chaque produit du catalogue, de générer 8 dimensions sémantiques (idéal pour, occasions, pièces, sujets photo, style, etc.). Résultat stocké dans un JSON local.
  - **Explication online** (toggle) : il rédige la réponse conversationnelle *« pourquoi ces produits matchent »*.

### Pourquoi Ollama plutôt qu'une API Claude/OpenAI ?
- **0 $ par requête**, pas de rate limit, pas de clé API à gérer.
- **Offline** après le download initial — on peut couper le wifi en pleine démo, tout continue à marcher.
- Argumentaire fort : *« tout tourne sur mon Mac, aucun appel externe »*.

### Pour toute la stack, on est sur **3 processus locaux** :
- `picta-print` (Next.js) sur `:1234`
- `backend` FastAPI sur `:8000`
- `ollama serve` (le LLM) sur `:11434`

Rien d'autre. Zéro Docker, zéro Postgres, zéro clé API.

---

## 5. La subtilité : enrichir les fiches avant de les embedder

La vraie difficulté n'était pas le moteur de recherche — c'était de **donner au modèle assez de signal** sur chaque produit. Une fiche Walgreens brute dit juste `canvas_11x14, 69,99 $, 11 inches, 300 DPI`. Le modèle d'embedding n'en tirera rien de sémantique.

**Solution** : on passe chaque produit dans un prompt strict à qwen qui génère :
- `ideal_for` : 8-12 phrases d'usage client (« idéal pour décorer un salon », « cadeau premium pour un mariage »…)
- `semantic_keywords` : 20-30 mots-clés FR/EN (modern, premium, family portrait, salon, cadeau, souvenir…)
- `context_phrases` : des phrases client complètes (« I need something for my living room », « un cadeau pour ma mère »…)
- `occasions`, `rooms_or_locations`, `photo_subjects`, `style_tags`

**Détail crucial** : un premier prompt trop "large" faisait halluciner qwen — un print à 0,79 $ se retrouvait tagué `elegant, premium, timeless`, ce qui pourrit le classement. J'ai dû réécrire le prompt avec des **règles dures** : les style_tags sont pris dans un **allowed set par tier de prix** (un produit < 15 $ ne peut **jamais** être tagué premium/luxury/elegant), les rooms dépendent de l'archetype (un magnet va sur un frigo, **jamais** sur un mur de salon). Résultat : l'enrichissement est honnête, le re-ranker a du signal à discriminer.

Ensuite, pour chaque produit, on concatène toutes ces dimensions en un gros texte, on embed, on stocke dans SQLite. L'indexation du catalogue entier prend ~17 min (dominé par qwen), **à ne faire qu'une fois**.

---

## 6. Queries à montrer en démo

### Intentions simples (latence ~500 ms, top-1 clean)

| Query | Top-1 | Ce qu'il faut remarquer |
|---|---|---|
| `un truc pour mon frigo` | `framed_magnet_4x4` | Le mot "frigo" → boost intent sur les magnets |
| `quelque chose de carré pour Instagram` | `print_4x4` ou `canvas_12x12` | Détection "carré" depuis specs + keywords |
| `rendu naturel style bois` | `wood_panel_8x10` / `bamboo_panel_8x10` | Style inféré depuis l'enrichment |
| `banderole mariage` | `banner_2x6` + `banner_2x8` | Archetype banner + occasion wedding |
| `my dog on my desk` | `mouse_pad_9x7.75` | EN fonctionne pareil que FR |

### Intentions complexes, multi-intent

| Query | Top-3 | Ce qu'il faut remarquer |
|---|---|---|
| `je voudrais décorer mon salon avec des photos de haute qualité mais je veux que ce soit design/modern/élégant` | canvas_16x20, framed_canvas_*, board_print_20x30 | 3 intentions combinées (salon + qualité + style) gérées simultanément |
| `album photo de notre voyage au Japon` | photobook_hardcover_8.5x11 (0,974 de confiance) | Archetype photobook dominant — net, sans ambiguïté |
| `cadeau design pour ma mère` | framed_canvas_8x10, framed_canvas_12x12 | Gift premium → framed_canvas emblématique |

### Les toggles à montrer en live

1. **« Expliquer avec l'IA »** → qwen rédige 3-4 phrases de justification en français, apparaît dans un encadré bleu dans la section « Comprendre la recherche ».
2. **« Décomposer la requête »** → qwen casse une query longue en 3 sous-requêtes, chacune embeddée séparément puis fusionnée. Utile pour les queries multi-intent.

Le panneau « Comprendre la recherche » expose aussi : les **signaux détectés** dans la query (chips vertes), les **latences** par étape (barres), et un **tableau des scores** par produit (cosine / boost / rerank / final).

---

## 7. Chiffres clés

| Métrique | Valeur |
|---|---|
| Produits indexés | **52** |
| Taille de l'index sur disque | ~600 Ko |
| Latence moyenne d'une recherche | **~500 ms** |
| Latence avec l'explication LLM activée | ~1,5 s |
| Coût par requête | **0 $** |
| Dépendances externes | **0** (tout en local après bootstrap) |
| Tests d'acceptation qui passent | **21 / 26** (les 5 restants remontent qualitativement des alternatives crédibles) |

---

## 8. Limites actuelles assumées

- **Catalogue figé** à 52 produits (on ajoute via un script + 1 commande).
- **Pas d'images** pour les bannières et les bundles de cartes (fallback emoji).
- **Le re-ranker est le goulot de latence** (~500 ms). Sur un serveur GPU en prod, ça serait ~50 ms.
- **Le LLM d'explication est opt-in** car il ajouterait ~1 s à chaque requête. Solution post-POC : le streamer en parallèle (voir section 9).

---

## 9. Axes d'amélioration

Classés par impact "démo weekly" vs effort :

1. **Streaming de l'explication LLM** en parallèle du retrieval. Les produits s'affichent en 500 ms, puis le texte d'explication apparaît **mot à mot en live** (style ChatGPT) dans l'encadré. Plus besoin de toggle, l'IA est visible par défaut. *~2 h de travail, très fort effet visuel.*
2. **Raccourci clavier ⌘K** pour focus la searchbar de partout. *Standard pro, 10 min.*
3. **Mode comparaison A/B** — une colonne "recherche keyword classique" (matching littéral) et une colonne "recherche sémantique" côte-à-côte sur la même query. **Démontre visuellement le delta** à un public non-technique. *1 h.*
4. **Dictée vocale** (bouton micro dans la searchbar) — l'utilisateur parle à l'app. Gimmick mémorable en live. *30 min.*
5. **Skeleton loaders** au premier fetch (au lieu du loader central). *15 min, perception pro.*
6. **Cache des queries** (re-taper une query = latence 0 ms). *15 min.*

Côté scalabilité, les prochaines étapes quand on voudra industrialiser :
- **Migration vers Cloud SQL + pgvector** — l'API est la même, migration DAO ~30 min.
- **Hébergement des modèles** sur Vertex AI ou une VM GPU, plutôt que localement.
- **Analytics des queries** pour identifier les cas où le POC rate (et itérer l'enrichissement).
- **Catalogue multi-partner** (Walgreens, CVS, autres) — il suffit d'étendre les IDs et de re-lancer l'enrichissement.

---

## 10. Les 3 messages à faire passer au weekly

1. **« La recherche sémantique résout un vrai problème user. »**
   Aujourd'hui, sans searchbar, le client scrolle et rate des produits. Avec le RAG, il décrit son intention en langage naturel, le moteur trouve. 30 secondes de démo live suffisent à le convaincre.

2. **« C'est faisable aujourd'hui, localement, sans coût d'infra. »**
   52 produits, 500 ms de latence, zéro API externe, 600 Ko d'index. Le POC tourne sur mon Mac — et la migration vers du prod (Cloud SQL + modèles hébergés) est un chemin propre, pas un rewrite.

3. **« L'IA générative n'est qu'une couche au-dessus. »**
   Le retrieval tout seul fonctionne déjà très bien. Le LLM (qwen) ajoute l'explication conversationnelle *« voici pourquoi »*. Prochaine étape : l'afficher par défaut en le streamant, effet ChatGPT sans pénalité de latence.

---

**Fin.**
