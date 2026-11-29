# Résultats — Partie 14 (T16 : paquets .whl et .tar.gz, Release)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock` (ajouts : `build` 1.6.1, `setuptools` 81.0.0).

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **302 passed** (19 fichiers de tests, dont `test_paquet.py` : 11 tests) · couverture **99,73 %** (seuil 95 %) |
| Couverture de `cli.py` et `config.py` | 100 % · 100 % |
| `ruff check .` | All checks passed |
| `mypy support_agent tests setup.py` | Success: no issues found in 62 source files |
| `actionlint` sur `ci.yml` · `docker compose config` | aucun problème · valide |

## Paquets construits (`python -m build`)

| Fichier | Taille | Contenu |
| --- | --- | --- |
| `support_agent-0.14.0-py3-none-any.whl` | 133 Ko | 52 fichiers : code, base de connaissances (57 articles), jeux d'évaluation, thème ; pur Python (toutes plateformes) |
| `support_agent-0.14.0.tar.gz` | 162 Ko | sources + `setup.py`, `MANIFEST.in`, `data/sample`, `data/eval`, `.streamlit/config.toml` : reconstruit le même `.whl` |
| Absents des deux | — | tests, docs, modèle `.joblib`, `.env`, comptes, tickets |

Commandes installées : `support-agent-api`, `support-agent-ui`, `support-agent-train`, `support-agent-comptes`.

## Installation réelle hors du projet (Windows, environnement Python vide)

| Étape | Résultat |
| --- | --- |
| `pip install support_agent-0.14.0-py3-none-any.whl` (dépendances comprises, torch CPU) | ~1 min |
| `support-agent-api --version` | `support-agent-api 0.14.0` |
| Configuration du paquet installé | sources : non · base de connaissances lue dans le paquet · écritures dans `SUPPORT_AGENT_HOME` |
| `support-agent-comptes demo` | 2 comptes créés hors du projet |
| `support-agent-api` sans modèle · `/chat` | `/health` ok · 503 « lancer d'abord `support-agent-train` » |
| Modèle ajouté · `/chat` « My VPN keeps disconnecting every 10 minutes » | `solution_proposee` · `reseau` · **KB-NET-01** |
| `support-agent-ui` (Chrome) | thème appliqué (fond `#f5f6f8`), pas de bouton Deploy, réponse KB-NET-01 |
| Dossier de lancement | resté vide : rien n'est écrit là où on lance les commandes |

## Job `paquet` de la CI, rejoué sur Linux (conteneur `python:3.11`)

| Étape | Résultat |
| --- | --- |
| `python -m build` | `.whl` 132 Ko · `.tar.gz` 120 Ko |
| Installation dans un venv vide (pip, torch CPU) | OK |
| Code utilisé | celui de `site-packages`, pas celui du dépôt |
| Compte, `support-agent-api`, `support-agent-ui` | `/health` : `modele_charge: true` · interface : `ok` |
| `/chat` | **KB-NET-01** |
| Tableau dans l'onglet Summary | fichiers et tailles |

## Release (job `release`)

| Règle | Vérifiée par |
| --- | --- |
| Seulement sur un tag `v*` (pas à chaque push) | `test_release_seulement_sur_un_tag` |
| Seulement si `paquet` et `docker` sont verts | idem |
| Tag = version de `support_agent/__init__.py` (`v0.14.0`), sinon échec | `test_extraction_de_la_version_comme_dans_la_release` |
| Seul job avec `contents: write` | idem |
| `v0.*` publiée en pré-version ; `v1.0.0` (partie 17) en version | idem |

## Défaut trouvé et corrigé

| Défaut | Correction |
| --- | --- |
| L'image Docker (`/app` sans `pyproject.toml`) aurait été prise pour un paquet installé | « installé » = rangé dans `site-packages` ; vérifié dans l'image : mode sources, mêmes dossiers qu'avant |
