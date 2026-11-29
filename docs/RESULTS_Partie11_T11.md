# Résultats — Partie 11 (T11 : CI avec entraînement du modèle et Docker)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock`.

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **244 passed** (16 fichiers de tests) · « Required test coverage of 95.0% reached. Total coverage: 99.75% » |
| `ruff check .` | All checks passed |
| `mypy support_agent tests` | Success: no issues found in 53 source files |
| `actionlint` 1.7.12 sur `.github/workflows/ci.yml` | aucun problème |

## Le seuil de 95 % fait bien échouer la CI

| Essai | Résultat |
| --- | --- |
| Suite complète | couverture 99,75 % → réussite |
| Un seul fichier de tests (`test_squelette.py`) | couverture 19,91 % → « FAIL Required test coverage of 95.0% not reached », code de sortie 1 |

## Job `modele` rejoué en local (mêmes commandes, Python 3.11, téléchargements en cache)

| Étape | Résultat |
| --- | --- |
| `datasets.construire` | 10 721 lignes · 16 retirées par l'anti-fuite |
| `train` | test 20 % : **F1 macro 0,89** · exactitude 0,892 · 126 s |
| `predict "My VPN keeps disconnecting every 10 minutes"` | `reseau` (0,95) · `KB-NET-01` |
| `evaluer validation` | F1 macro 0,917 · top-1 0,848 · top-3 0,962 |
| `bilan_tickets` | 10 tickets créés / 10 attendus · 10 corrects · 0 en trop |
| `rapport_ci --verifier` | code de sortie 0 (aucun objectif tenu n'a régressé) |

Tableau produit pour l'onglet **Summary** du run :

| Mesure | Valeur | Objectif | État |
| --- | --- | --- | --- |
| F1 macro | **0.917** | ≥ 0,85 | ✅ |
| Bon article en top-1 | **84.8%** | ≥ 75 % | ✅ |
| Bon article en top-3 | **96.2%** | ≥ 90 % | ✅ |
| Cas critiques manqués | **0 / 30** | ≤ 1 | ✅ |
| Hors sujet refusés | **12 / 15** | ≥ 90 % | ⚠️ pas encore atteint |
| 30 conversations : tickets attendus, aucun en trop | **10 créés · 10 corrects · 0 en trop** | 10 attendus | ✅ |

Le hors sujet est affiché mais ne fait pas échouer la CI : c'est le seul objectif de la fiche pas encore atteint. Les autres font échouer le job s'ils régressent (testé : F1 0,80, top-1 0,70, top-3 0,85, 2 critiques manqués, 1 ticket en trop → échec).

## Job `docker` rejoué en local (Docker Desktop 29.4, projet séparé `ci-local`)

| Étape | Résultat |
| --- | --- |
| `docker compose up -d --no-build` | `api` et `ui` healthy en ≈ 10 s |
| `/health` · interface | `"status":"ok"` · `/_stcore/health` = ok · page d'accueil HTTP 200 |
| `/chat` sans modèle | 503 |
| Utilisateur du conteneur | uid 1000 (pas root) |
| Modèle du job `modele` copié dans le volume, API redémarrée | `/chat` → `solution_proposee` · `reseau` · **`KB-NET-01`** |
| `docker compose down -v` | volumes `ci-local` supprimés ; volumes `agent-support-info_*` intacts |

Le run réel sur GitHub (critère « workflow vert sur `main` ») se vérifie dans l'onglet Actions après le push de cette partie. Le 1er run télécharge les données (≈ 10 min au total) ; les suivants utilisent le cache.
