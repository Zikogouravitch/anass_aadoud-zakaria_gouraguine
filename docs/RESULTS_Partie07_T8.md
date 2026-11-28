# Résultats — Partie 07 (T8 : `/assist` et onglet fichier)

## Tests et qualité du code

| Outil | Résultat |
| --- | --- |
| `pytest` | **189 passed** |
| Couverture | **99 %** (1 724 instructions) |
| `ruff` | All checks passed |
| `mypy` | Success: no issues found in 44 source files |

## Traitement d'un fichier CSV (`POST /assist/csv`, vrai modèle)

| Fichier | Lignes | Durée | Critiques en tête | Critiques signalés |
| --- | --- | --- | --- | --- |
| `jeu_validation.csv` | 120 | 1,1 s (~9 ms / ligne) | oui | 32, dont **30 / 30 attendus** et 2 en plus |
| `tobi_bueck_extrait.csv` (tickets longs) | 100 | 2,5 s (~25 ms / ligne) | oui | 57 |

Les 2 critiques signalés en plus :
- « Nobody can hear me because the microphone… » : le mot « nobody » est pris pour beaucoup de personnes touchées ;
- « I lost access to my email after changing my phone number for MFA » : classé en sécurité.

## Prédiction par lot

| Mesure | Résultat |
| --- | --- |
| `predire_lot` comparé à `predire`, message par message | résultats identiques (testé) |
| Coût par ligne sur un fichier | ~9 à 25 ms selon la longueur |

## Comparaison : correction orthographique avant et après le correctif de sécurité

Mots corrects modifiés par la 1re version :

| Mot | 1re version | Version sûre |
| --- | --- | --- |
| promised | compromised | inchangé |
| ransom | random | inchangé |
| stole | solve | inchangé |
| tone | one | inchangé |
| renewing | reviewing | inchangé |
| choppy | copy | inchangé |
| printr brokn (vraie faute) | printer broken | printer broken |

Effet sur des messages de la validation :

| Message | 1re version | Version sûre |
| --- | --- | --- |
| We are still waiting for the refund you promised | `securite`, critique (fausse alerte) | `INDETERMINE` (tri humain) |
| All my files have a strange extension and a ransom note appeared | dépendait des autres mots | `securite`, critique |
| Someone stole my work laptop from my car | dépendait des autres mots | `securite`, critique |

Mesure de départ (validation, modèle réentraîné) :

| Mesure | 1re version | Version sûre |
| --- | --- | --- |
| F1 macro | 0,917 | 0,917 |
| Top-1 | 0,838 | **0,848** |
| Top-3 | 0,962 | 0,962 |
| Cas critiques manqués | 0 / 30 | 0 / 30 |
| Hors sujet refusés | 13 / 15 | 12 / 15 |
| Bilan des 30 conversations | 10 / 10 tickets | 10 / 10 tickets |

Le refus en plus de la 1re version venait d'une erreur de correction : « leaking » devenait « leading ».
