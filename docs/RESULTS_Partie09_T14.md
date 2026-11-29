# Résultats — Partie 09 (T14 : graphiques de l'onglet « A file of tickets »)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock`.

| Outil | Résultat |
| --- | --- |
| `pytest` | **213 passed** (13 fichiers de tests) |
| Couverture | **99 %** (1 930 instructions) |
| `ruff` | All checks passed |
| `mypy` | Success: no issues found in 49 source files |

## Graphiques sur un vrai fichier (`jeu_validation.csv`, vrai modèle)

| Graphique | Contenu |
| --- | --- |
| Tickets in this file by category | Hardware 19 · Security 15 · Billing 14 · Outage 13 · Accounts & access 13 · Network 13 · Software 11 · Off-topic 12 · Undetermined 10 |
| Tickets in this file by priority | High 33 · Medium 72 · Low 15 |

Total : 120 tickets dans chaque graphique.

## Contrôles du rendu (clair et sombre)

| Contrôle | Résultat |
| --- | --- |
| Couleur | la même que l'onglet Statistics, déjà validée (contraste ≥ 3:1 sur les deux fonds) |
| Chiffres au bout des barres | tous visibles, aucun coupé |
| Ordre par catégorie | 1re version : « Off-topic » (12) classé au milieu des catégories IT → corrigé : catégories IT de la plus grande à la plus petite, puis « Off-topic » et « Undetermined » toujours en bas |
| Ordre par priorité | ordre naturel High → Medium → Low |
| Sans fichier déposé | aucun graphique affiché |

## Vérification dans un vrai navigateur (Chrome, application lancée)

| Contrôle | Résultat |
| --- | --- |
| 1re version, hauteur de 32 px par barre | **graphiques écrasés** : Streamlit ajuste le graphique à sa hauteur **titre compris** → barres collées, noms manquants (« Network », « Medium ») ; l'export PNG ne le montrait pas |
| Correction : 50 px pour le titre + 36 px par barre | toutes les barres, noms et chiffres visibles, dans les deux onglets |
| 1er affichage d'un onglet à graphiques | quelques secondes de chargement la 1re fois (le navigateur télécharge le moteur de graphiques) |
