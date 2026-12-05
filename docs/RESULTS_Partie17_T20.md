# Résultats — Partie 17 (T20 : MLflow, suivi et registre des modèles)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock` (ajout : MLflow 3.18.0).

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` (dépôt Git, après `dvc checkout`) | **339 passed** (24 fichiers de tests, dont `test_registre.py` : 11 tests) · couverture **99,76 %** |
| Couverture de `registre.py` | 100 % |
| `ruff check .` | All checks passed |
| `mypy support_agent tests` | Success: no issues found in 67 source files |
| `actionlint` sur `ci.yml` | aucun problème |

## Pipeline (`dvc repro`)

```
data/raw.dvc → donnees → entrainement → validation → registre
                                      ↘ bilan ──────↗
```

L'étape `registre` crée un run MLflow et une version du registre, puis vérifie les seuils (échec = `dvc repro` et la CI échouent) et compare au champion.

## Runs et registre (pipeline + 3 expériences `dvc exp run`)

| Version | Paramètre changé | F1 validation | Empreinte des prédictions | Seuils | Décision | Alias |
| --- | --- | --- | --- | --- | --- | --- |
| **1** | — (base : C 1, seuil 0,5, min_df 2) | 0,917 | `f434e94a99c2` | respectés | premier modèle conforme | **`champion`** |
| 2 | `modele.min_df=1` | **0,934** | `8f430f9fa524` | respectés | meilleur de +0,017 : à promouvoir à la main | `challenger` |
| 3 | `modele.seuil=0.4` | 0,925 | `aa2f088d9874` | respectés | +0,008 : sous la marge de 0,01 | — |
| 4 | `modele.C=0.5` | 0,917 | `6b2a36a707ec` | respectés | pas mieux que le champion | — |

Chaque run enregistre : 4 paramètres + nombre de lignes et version du code ; 14 métriques (validation, test 20 %, bilan des conversations, durée) ; les fichiers de mesure, `params.yaml`, `dvc.lock` ; le modèle au format MLflow (pyfunc, avec sa signature). Chaque version est étiquetée : empreinte des prédictions, commit Git, empreintes DVC des données et du modèle, seuils respectés, décision.

## Contrôles

| Contrôle | Résultat |
| --- | --- |
| Champion rechargé depuis le registre (`models:/agent-support-info@champion`) | « My VPN keeps disconnecting… » → `reseau`, 0,947, KB-NET-01 · « I clicked a phishing link… » → `securite`, critique, KB-SEC-01 |
| Même pipeline relancé | nouvelle version reconnue « identique au champion » (mêmes prédictions), champion inchangé |
| Base MLflow neuve (autre PC, CI) avec `models/champion.json` | le modèle refait est reconnu comme le champion (« modèle reproduit ») ; `champion.json` n'est pas écrasé |
| Version qui ne respecte pas les seuils | refusée au registre, promotion impossible, `dvc repro` en échec |
| Promotion d'une version dont les paramètres ≠ `params.yaml` | refusée (l'application sert toujours le modèle du pipeline) |
| Promotion | l'ancien champion prend l'alias `precedent` ; `models/champion.json` est réécrit |

## Champion et mesure finale

| | Valeur |
| --- | --- |
| Champion | version 1 : C 1,0 · seuil 0,5 · min_df 2 · F1 validation 0,917 |
| Empreinte des prédictions du champion | `f434e94a99c2` |
| Empreinte des prédictions du modèle de la mesure finale (fichier `915a7a5bb65c`) | **`f434e94a99c2`** : identique |
| Conséquence | la mesure finale déjà faite (lecture unique du jeu indépendant) porte bien sur le champion |

Le challenger (min_df = 1, F1 0,934 sur la validation) n'est **pas** promu : il ferait un nouveau modèle, et la mesure finale devrait alors être refaite avec une seconde lecture tracée du jeu indépendant.

## CI (job `modele`)

`dvc repro` (avec l'étape `registre`) → seuils bloquants → Summary : rapport du registre (décision, seuils, empreinte, champion, « modèle reproduit à l'identique ») → base MLflow du run téléchargeable (artifact `mlflow`).
