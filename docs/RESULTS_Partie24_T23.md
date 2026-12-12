# Résultats — Partie 24 (T23 : Docker complété, base vectorielle ChromaDB, client Ollama)

## Base de connaissances découpée et indexée

| Mesure | Valeur |
| --- | --- |
| Documents | **67** : 10 guides `kb/*.md` (toutes les catégories IT) + 57 articles |
| Passages (chunking : par section, blocs entiers, 90 mots au plus, chevauchement 15) | **221** · 33,9 mots en moyenne · 85 au plus |
| Passages par catégorie | compte_acces 33 · facturation 29 · logiciel 37 · materiel 29 · panne_service 29 · reseau 35 · securite 29 |
| Collection ChromaDB | `base_connaissances`, distance cosinus, vecteurs MiniLM (384 dimensions) |
| Empreinte du contenu indexé | `ee6917a22d47` (`models/index_kb.json`, métrique de l'étape DVC `index`) |
| Ingestion relancée sans changement | 0 ajouté, 0 retiré, même `index_kb.json` |

## Recherche par similarité (MiniLM réel)

| Question | 1er passage | Score |
| --- | --- | --- |
| My VPN keeps disconnecting every 10 minutes | KB-NET-01#1 (Symptoms) | 0,739 |
| how long is a password valid before it expires | GUIDE-MDP#1 (Password rules) | 0,677 |
| my badge does not release my print | GUIDE-IMPRESSION#3 (Nothing prints) | 0,773 |

Contexte retenu pour « my badge does not release my print » (k = 3) : GUIDE-IMPRESSION et KB-HW-01, au plus 2 passages par document.

## Docker

| Contrôle (essai local, Docker Desktop 29.4.1) | Résultat |
| --- | --- |
| `docker compose config` avec les profils rag, llm, mlflow, train | valide |
| `chroma` (chromadb/chroma:1.5.9, lecture seule, `cap_drop: ALL`) | healthy |
| `index` dans Docker (bind mount `./kb` en lecture seule, conteneur en lecture seule) | 221 passages envoyés au serveur |
| `GET /kb/recherche` par l'API conteneurisée (uid 1000, lecture seule) | GUIDE-IMPRESSION#3, #2, #1 |
| `chroma` arrêté | 503 « serveur ChromaDB injoignable » |
| Réseaux | api : front + back · ui : front · chroma, ollama : back, aucun port publié |
| Journaux de l'API | json-file, 10m × 3 |
| `ollama` (ollama/ollama:0.40.19) + `ollama-modele` (qwen2.5:0.5b) | `python -m support_agent.rag.llm --verifier` depuis l'API : modèle présent, sortie structurée `{"ok": true, "mot": "pong"}` validée |
| `mlflow` (ghcr.io/mlflow/mlflow:v3.18.0, bind mount du projet) | healthy, interface 200 sur 127.0.0.1:5000 |
| `HEALTHCHECK` de l'image | `/health` de l'API |
| hadolint | aucun avertissement |
| Trivy (CRITICAL, HIGH corrigeables) | 10 HIGH Debian (util-linux, glibc) avec une couche `apt-get upgrade` en cache ; **0** après reconstruction avec `MAJ_SECURITE` (la CI passe le numéro du run) ; aucune pour les nouvelles dépendances Python |

## Dépendances

| Ajout | Version (lock) |
| --- | --- |
| `chromadb` (exécution) | 1.5.9, + 35 dépendances ; aucune version existante changée |

L'exécutable Windows n'embarque pas ChromaDB (`excludes`) : le chat y marche comme en 1.0.0.

## Tests et qualité du code

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **434 passed**, 1 skipped (DVC hors dépôt Git) · couverture **99,74 %** (`support_agent/rag/` : 100 %) |
| `ruff check .` | All checks passed |
| `mypy support_agent tests` | Success: no issues found in 81 source files |
| `dvc repro index` puis `dvc status index` | Data and pipelines are up to date |

Le modèle, ses mesures et le champion ne changent pas : l'étape `index` ne dépend pas du modèle, et aucune dépendance des étapes `entrainement` à `registre` n'a changé.
