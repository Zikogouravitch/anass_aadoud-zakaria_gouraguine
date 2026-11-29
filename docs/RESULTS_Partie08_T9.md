# Résultats — Partie 08 (T9 : `/stats`, `/feedback`, onglet Statistics)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock`.

| Outil | Résultat |
| --- | --- |
| `pytest` | **207 passed** (12 fichiers de tests) |
| Couverture | **99 %** (1 921 instructions) |
| `ruff` | All checks passed |
| `mypy` | Success: no issues found in 48 source files |

## Critère de T9 : `/stats` après 3 tickets créés (vrai modèle, serveur uvicorn)

| Conversation | Résultat |
| --- | --- |
| I clicked a link in a strange email and typed my password → confirmation | `ticket_cree` · INC-00001 |
| My VPN keeps disconnecting every 10 minutes → 2 échecs → confirmation | `ticket_cree` · INC-00002 |
| Please create a user account for the new trainee → confirmation | `ticket_cree` · INC-00003 |
| Excel freezes when I open a large file → résolu | `resolue` |
| What's the weather tomorrow? | `hors_sujet` |

`GET /stats` :

| Mesure | Valeur |
| --- | --- |
| Tickets | 3, dont 1 critique |
| Tickets par catégorie | `securite` 1 · `reseau` 1 · `compte_acces` 1 (autres catégories à 0) |
| Tickets par groupe | Security team 1 · Network 1 · Identity & access 1 |
| Incidents terminés | 4 (3 tickets + 1 résolu ; le hors sujet n'est pas compté) |
| Résolus par l'agent | 1 · taux 0,25 |
| Avis | 4, dont 1 utile · taux 0,25 |

## Statistiques après redémarrage

| Vérification | Résultat |
| --- | --- |
| `/stats` avant et après un redémarrage de l'API (mêmes fichiers `tickets/`) | identiques |
| Conversation reprise après redémarrage | même état, même essai ; « no » propose bien l'article suivant |

## Graphiques de l'onglet Statistics

| Contrôle | Résultat |
| --- | --- |
| Couleur des barres (clair `#2a78d6`, sombre `#3987e5`), validateur du guide dataviz | PASS : bande de clarté, chroma, contraste ≥ 3:1 sur le fond |
| Rendu regardé (clair et sombre) | 1re version : chiffre de la plus grande barre coupé, cadre gris → corrigés (marge de 15 %, cadre retiré) |
| Ordre des barres | la plus grande catégorie en haut ; la priorité garde l'ordre high → medium → low |
| Graphiques sans données | message « no data yet » au lieu d'un graphique vide |

## Vérification dans un vrai navigateur (Chrome, application lancée)

| Contrôle | Résultat |
| --- | --- |
| 1re version, hauteur de 32 px par barre | **graphiques écrasés** : Streamlit ajuste le graphique à sa hauteur **titre compris** → barres collées, noms manquants (« Network », « Medium ») ; l'export PNG ne le montrait pas |
| Correction : 50 px pour le titre + 36 px par barre | toutes les barres, noms et chiffres visibles, dans les deux onglets |
| 1er affichage d'un onglet à graphiques | quelques secondes de chargement la 1re fois (le navigateur télécharge le moteur de graphiques) |
