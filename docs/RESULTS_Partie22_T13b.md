# Résultats — Partie 22 (T13, 2/2 : démonstration, README final, v1.0.0)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock`, dans un clone Git neuf, sans données DVC (comme la CI).

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **383 passed** (26 fichiers de tests, dont `test_livraison.py` : 4 tests et `test_rapport.py` : 4 tests) · couverture **99,70 %** (seuil 95 %) |
| `ruff check .` | All checks passed |
| `mypy support_agent tests setup.py windows/SupportAgent.py` | Success: no issues found in 74 source files |
| `actionlint` sur `ci.yml` | aucun problème |

## Démonstration jouée et chronométrée (Chrome, version 1.0.0, modèle champion, 2026-12-05)

| # | Étape | Durée (application) | Résultat vérifié |
| --- | --- | --- | --- |
| 1 | Connexion employé | 9,3 s | accueil du chat |
| 2 | « My VPN keeps disconnecting every 10 minutes » | 3,6 s | KB-NET-01, Network · 95 % · Medium |
| 3 | Not solved | 3,1 s | KB-NET-03 |
| 4 | Not solved | 3,1 s | brouillon de ticket |
| 5 | Create ticket | 3,1 s | INC-00001 |
| 6 | Track this ticket | 3,6 s | Open, équipe Network |
| 7 | « I clicked a link in a phishing email and typed my password » | 3,6 s | Security · 97 % · High · Critical, escalade immédiate, Security team, 4 hours |
| 8 | Create ticket | 3,1 s | INC-00002 |
| 9 | « What is the best pizza in town? » | 3,6 s | refus poli, Off-topic |
| 10 | Connexion technicien | 6,3 s | 4 pages |
| 11 | Dépôt de `jeu_validation.csv` | 10,7 s | 120 tickets, 32 critiques en tête, 49 « need a technician », 12 hors sujet |
| 12 | Statistics | 5,6 s | graphiques |
| 13 | Dark mode | 2,6 s | thème sombre |
| | **Total** | **70 s** | 13 / 13 étapes conformes |

Réponses identiques à la première répétition (2026-11-29, 73 s) : le champion a les mêmes prédictions que le modèle mesuré. Plan minuté avec les explications : **4 min 20** (`docs/DEMO.md`), sous la limite de 5 min. Captures : `docs/demo/01…13`.

## Documents livrés

Le compte rendu (`docs/RAPPORT.md`) est livré dans la partie 21 (Zakaria).

| Document | Contenu |
| --- | --- |
| `docs/DEMO.md` | préparation (dont le secret Docker), plan B, 13 étapes minutées avec les réponses réelles, questions probables (dont reproductibilité et secrets) |
| `README.md` | version 1.0.0, démarrage rapide (exécutable, pip, Docker, `dvc repro`, sources), mesure finale, liens |
| `docs/releases/v1.0.0.md` | notes de la Release finale : ajouts depuis 0.15.0 (DVC, MLflow, Docker multi-étapes, secrets et sécurité, bibliothèques corrigées, mesure finale) |

## Cohérence vérifiée par les tests (`test_livraison.py`)

| Vérification | Résultat |
| --- | --- |
| Version | `1.0.0` dans le code, les notes et les noms des fichiers |
| Chiffres des notes et du README | identiques à `models/eval_independant.json` (F1 0,82 · top-1 0,812 · top-3 0,973 · 6 / 32) |
| Démonstration | 13 étapes vérifiées, total < 5 min, captures présentes |
| Liens du README | fichiers et ancres existants (dont `#données-et-pipeline-versionnés-dvc`) |

## Release v1.0.0 (après le tag)

Publiée par la CI si les 5 jobs sont verts : `SupportAgent-1.0.0-windows.zip`, `support_agent-1.0.0-py3-none-any.whl`, `support_agent-1.0.0.tar.gz`, avec les notes de `docs/releases/v1.0.0.md`.
