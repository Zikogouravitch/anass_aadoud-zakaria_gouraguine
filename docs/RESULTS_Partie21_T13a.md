# Résultats — Partie 21 (T13, 1/2 : compte rendu final)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock`, dans un clone Git neuf, sans données DVC (comme la CI).

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **379 passed** (25 fichiers de tests, dont `test_rapport.py` : 4 tests) · couverture **99,70 %** (seuil 95 %) |
| `ruff check .` | All checks passed |
| `mypy support_agent tests setup.py windows/SupportAgent.py` | Success: no issues found in 73 source files |

## Document livré : `docs/RAPPORT.md`

| Section | Contenu |
| --- | --- |
| 1. Résumé | l'agent, la mesure finale (F1 0,82 · top-3 97 % · top-1 81 %), les trois façons de le lancer, l'outillage MLOps de la semaine 4 |
| 2. Problème et objectif | cadrage de la semaine 1, fonctionnalités F1 à F3 livrées |
| 3. Architecture | schéma (mermaid) et briques : modèle, API, sécurité, interface, livraison, **DVC, MLflow, image multi-étapes, secrets** |
| 4. Données | sources, 10 721 lignes d'entraînement, jeux d'évaluation |
| 5. Choix du modèle | configurations comparées sur la validation, seuil d'abstention |
| 6. Résultats | tableau départ / final, lecture des résultats, **la mesure vaut pour le modèle livré** (`f434e94a99c2`, `models/mesure_finale.json`) |
| 7. Qualité et livraison | tests, CI (pipeline DVC + registre MLflow), reproductibilité, Docker (hadolint, Trivy, conteneurs contrôlés) |
| 8. Écarts avec le cadrage | dont les ajouts T14 à T22 |
| 9. Limites et intégrité | 3 objectifs non atteints, modifications du jeu indépendant avant lecture, stockage DVC et MLflow locaux, Trivy |
| 10. Suite proposée | ampleur des pannes, sécurité sans mot-clé, nouveau jeu jamais lu |
| 11. Organisation | les 22 parties, leur tâche et leur responsable |

## Cohérence vérifiée par les tests (`test_rapport.py`)

| Vérification | Résultat |
| --- | --- |
| Les 11 sections, le schéma, les notions de la semaine 4 | présents |
| Chiffres du rapport | identiques à `models/eval_independant.json` (F1 0,82 · top-1 0,812 · top-3 0,973 · 6 / 32 · 10 / 14) |
| Trace de la lecture unique | empreinte `551850fd07a2` citée |
| Lien mesure ↔ champion | empreinte `f434e94a99c2` et `models/mesure_finale.json` cités |
| Organisation | parties 21 (Zakaria) et 22 (Anass) |

La démonstration, le README final et la version `1.0.0` sont livrés dans la partie 22 (Anass).
