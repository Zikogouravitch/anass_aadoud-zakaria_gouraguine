# Résultats — Partie 16 (T19 : DVC, données et pipeline versionnés)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock` (ajout : DVC 3.67.1).

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` (dans un dépôt Git, après `dvc checkout`) | **328 passed** (23 fichiers de tests, dont `test_dvc.py` : 12 tests) · couverture **99,74 %** |
| `ruff check .` | All checks passed |
| `mypy support_agent tests` | Success: no issues found in 65 source files |
| `actionlint` sur `ci.yml` | aucun problème |

## Pipeline (`dvc repro`, 8 min sur CPU)

```
data/raw.dvc → donnees → entrainement → validation
                                      ↘ bilan
```

| Étape | Commande | Paramètres | Sorties (cache DVC) | Métriques (Git) |
| --- | --- | --- | --- | --- |
| `donnees` | `datasets.construire --hors-sujet 1500` | `donnees.hors_sujet` | `entrainement.csv`, `resume.json` | — |
| `entrainement` | `train` | `modele.C`, `modele.seuil`, `modele.min_df` | `models/support.joblib` | `metrics.json` |
| `validation` | `evaluer validation` | `modele.seuil` | — | `eval_validation.json` |
| `bilan` | `bilan_tickets` | `modele.seuil` | — | `bilan_tickets.json` |

Le jeu indépendant n'est évalué par aucune étape (vérifié par un test) ; `donnees` lit seulement ses textes pour les retirer de l'entraînement.

## Versionnage et remote

| Vérification | Résultat |
| --- | --- |
| `dvc add data/raw` | 53 fichiers, 74 Mo → `data/raw.dvc` (empreinte du dossier) |
| `dvc push` vers le remote `../agent-support-dvc` | 56 fichiers, 87 Mo |
| `git clone` puis `dvc pull` | données et modèle revenus ; empreinte du modèle identique à l'original |
| `dvc status` dans le clone | **Data and pipelines are up to date.** |
| Fichiers suivis par Git | 157, dont **aucun** gros fichier (`.joblib`, `data/raw`, `data/processed`, cache) |

## Reproductibilité

| Contrôle | Résultat |
| --- | --- |
| Données d'entraînement refaites par `dvc repro` | identiques octet par octet à celles du modèle mesuré (10 721 lignes) |
| Validation du modèle refait | F1 0,917 · top-1 0,848 · top-3 0,962 · 0 / 30 : identique à T7 |
| Prédictions sur les 120 messages de validation (catégorie et confiance à 10⁻⁶) | **identiques** au modèle de la mesure finale |
| Octets du fichier `.joblib` | différents à chaque entraînement (ordre interne des ensembles Python, mélange de LinearSVC sans graine) ; le modèle n'a pas été modifié pour cela, afin que la mesure finale reste valable |

## Expériences d'hyperparamètres (`dvc exp run -S`, une valeur changée à la fois, validation)

| Expérience | F1 macro | Top-1 / top-3 | Abstention | Exactitude des réponses données | Critiques manqués | Hors sujet refusés | Tickets corrects | Conversations conformes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **Base** (C = 1, seuil 0,5, min_df 2) | 0,917 | 0,848 / 0,962 | 8,3 % | 0,936 | 0 / 30 | 12 / 15 | 10 / 10 | 29 / 30 |
| `modele.min_df=1` | **0,934** | 0,848 / 0,962 | 10,0 % | 0,944 | 0 / 30 | 12 / 15 | 10 / 10 | 29 / 30 |
| `modele.seuil=0.4` | 0,925 | 0,848 / 0,962 | 3,3 % | 0,931 | 0 / 30 | **13 / 15** | 10 / 10 | **30 / 30** |
| `modele.seuil=0.6` | 0,917 | 0,848 / 0,962 | 18,3 % | 0,949 | 0 / 30 | 12 / 15 | 9 / 10 | 28 / 30 |
| `modele.C=2.0` | 0,909 | 0,848 / 0,962 | 10,8 % | 0,935 | 0 / 30 | 11 / 15 | 10 / 10 | 29 / 30 |
| `modele.C=0.5` | 0,917 | 0,848 / 0,962 | 7,5 % | 0,946 | 0 / 30 | 12 / 15 | 10 / 10 | 29 / 30 |

Le test sur 20 % tenus à part reste entre 0,888 et 0,890 pour toutes les expériences. Le choix du modèle champion (et ses conséquences sur la mesure finale) est fait en T20 avec MLflow.

## Fins de ligne

Les empreintes DVC portent sur les octets : un fichier CRLF (Windows) et le même en LF (Git) n'ont pas la même empreinte. Corrections :

| Élément | Avant | Après |
| --- | --- | --- |
| 65 fichiers texte de la partie | CRLF | LF, comme dans Git (`.gitattributes`) |
| JSON et CSV écrits par le pipeline | CRLF sous Windows | LF partout (`newline="\n"`) |
| Clone sur un autre PC | étapes vues « modifiées » | « up to date » |

## CI (job `modele`)

Téléchargements seulement si le cache est vide → `dvc add data/raw` → `dvc repro` → `dvc status` doit être « up to date » → prototype → résultats dans Summary, avec le graphe du pipeline (`dvc dag --md`) et les paramètres (`dvc params diff --all --md`).
