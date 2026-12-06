# Fiche de suivi, semaine 4 : MLOps, mesure finale et livraison

Période couverte : du 30/11/2026 au 06/12/2026 · fiche rédigée le 06/12/2026, à partir de l'historique Git et des fichiers `docs/RESULTS_PartieNN_Tx.md`

## Mode d'emploi

Une seule fiche par groupe, relue par chaque membre ; chaque membre valide sa ligne de la rubrique 6. Les chiffres viennent des fichiers du dépôt et peuvent être recalculés par les commandes indiquées.

## 1. Identification

| Élément | Réponse |
| --- | --- |
| Groupe | Aadoud Anass (anass0031) & Gouraguine Zakaria (Zikogouravitch) |
| Projet | Agent_support_info : agent de support informatique de premier niveau (sujet 9) |
| Dépôt | https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine |
| Livrable de la semaine | Cycle de vie du modèle outillé (DVC, MLflow), image Docker multi-étapes et secrets, mesure finale reliée au modèle livré, compte rendu, démonstration, version `1.0.0` |
| Tag Git | `v1.0.0` ([11ea9e5](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/11ea9e5)) : Release publiée par la CI (exécutable Windows, `.whl`, `.tar.gz`) |

## 2. Relecture des engagements de la semaine 3

| Engagement pris en semaine 3 | Responsable | Tenu ? | Preuve |
| --- | --- | --- | --- |
| DVC (T19) ; image Docker multi-étapes (T21) | Gouraguine Zakaria | Oui | [33f5f59](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/33f5f59) et sa correction [93405c1](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/93405c1) ; [02add6a](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/02add6a) : image 2,7 → 2,1 Go, sans pip |
| MLflow (T20) ; secrets Compose et conteneurs durcis (T22) | Aadoud Anass | Oui | [074ebb7](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/074ebb7) ; [ca0bec0](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/ca0bec0) : Trivy 0 vulnérabilité critique ou haute corrigeable |
| Mesure finale reliée au modèle livré (T12), compte rendu, démonstration, `v1.0.0` (T13) | Zakaria (T12, T13 1/2), Anass (T13 2/2) | Oui | [a83b0fa](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/a83b0fa), [0236522](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/0236522), [11ea9e5](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/11ea9e5) ; Release `v1.0.0` |

## 3. Livrable de la semaine : ce qui se démontre

| Élément | Démonstration |
| --- | --- |
| Données et pipeline versionnés (DVC) | `dvc repro` refait les 5 étapes (données, entraînement, validation, bilan, registre) dans un clone neuf ; `dvc dag`, `dvc metrics show`, expériences `dvc exp run -S modele.C=…` |
| Suivi des modèles (MLflow) | Un run par entraînement (paramètres, mesures, empreintes DVC, commit) ; registre `agent-support-info` ; alias `champion` donné seulement si F1 ≥ 0,85, top-1 ≥ 0,75, top-3 ≥ 0,90, ≤ 1 cas critique manqué et bilan des tickets exact ; sinon la CI échoue |
| Image Docker multi-étapes | `builder` / `runtime` ; image finale sans pip ni compilateur, correctifs Debian appliqués ; 2,1 Go au lieu de 2,7 |
| Secrets et sécurité | `python -m support_agent.gestion_secrets creer` ; secret JWT monté dans l'API seulement (`/run/secrets`) ; conteneurs non root, en lecture seule, sans capacités ; hadolint et Trivy en CI ; un jeton est refusé après rotation du secret |
| Démonstration | Scénario 1.3 rejoué le 05/12 avec la version 1.0.0 : 13 étapes, 70 s de manipulations (`docs/DEMO.md`, captures `docs/demo/`) |
| Livraison | Release `v1.0.0` : `SupportAgent-1.0.0-windows.zip`, `support_agent-1.0.0-py3-none-any.whl`, `support_agent-1.0.0.tar.gz` ; compte rendu `docs/RAPPORT.md` |

## 4. Résultats mesurés

**Mesure finale (T12)**, sur `jeu_independant.csv` (126 messages), lue une seule fois le 29/11/2026 (`models/eval_independant.json`, `models/independant_lu.json`) :

| Critère de la semaine 1 | Cible | Départ (validation, semaine 2) | Final (indépendant) | Atteint |
| --- | --- | --- | --- | --- |
| F1 macro | ≥ 0,85 | 0,917 | **0,82** | **non** |
| Bon article en top-1 | ≥ 75 % | 84,8 % | **81,2 %** | oui |
| Bon article en top-3 | ≥ 90 % | 96,2 % | **97,3 %** | oui |
| Cas critiques manqués | ≤ 1 | 0 / 30 | **6 / 32** | **non** |
| Hors sujet refusés | ≥ 90 % | 80 % | **71 %** (10 / 14), aucun refus à tort | **non** |
| Tickets des 30 conversations | 10, 0 en trop | 10 / 10 | 10 / 10, 0 en trop | oui |
| Temps par message | < 2 s | 13,7 ms | 15,7 ms | oui |

Erreurs analysées : les pannes générales sont classées selon le service cité (« Microsoft Teams is down for the entire office » → logiciel ; rappel `panne_service` 0,50) ; la sécurité sans mot-clé est mal reconnue (« I left my laptop in a taxi », « TeamViewer was installed without my knowledge »). Les règles d'escalade rattrapent 7 des 13 cas critiques mal classés. Le modèle n'a pas été corrigé sur ce jeu, pour ne pas fausser la mesure.

**La mesure vaut pour le modèle livré** : le champion du registre, réentraîné par le pipeline DVC avec des bibliothèques mises à jour, donne exactement les mêmes 120 prédictions de validation que le modèle mesuré (empreinte `f434e94a99c2`, `models/mesure_finale.json`, vérifié par un test). Le jeu indépendant n'a pas été relu.

Qualité : 383 tests verts, couverture 99,70 %, ruff et mypy sans erreur ; 6 jobs CI (tests, modèle, Docker, paquet, exécutable, Release).

## 5. Écarts avec le cadrage

| Prévu | Réalisé | Raison |
| --- | --- | --- |
| Projet en 3 semaines | 4 semaines : DVC, MLflow, Docker multi-étapes, secrets (T19 à T22) | Notions MLOps ajoutées au programme |
| Mesure finale poussée en semaine 3 | Poussée en semaine 4, reliée au champion | Le modèle a été réentraîné par le pipeline après la lecture ; on montre qu'il est identique au lieu de relire le jeu |
| Trois cibles de la semaine 1 | Non atteintes sur le jeu indépendant (F1, cas critiques, hors sujet) | Rapportées telles quelles, avec leur cause ; correction prévue sur un nouveau jeu jamais lu |
| Release `v1.0.0` qui marche telle quelle | L'exécutable du premier zip `1.0.0` n'affichait pas l'interface (rubrique 8) | Erreur de la recette PyInstaller, invisible pour le contrôle de la CI |

## 6. Travail réalisé en semaine 4

| Membre | Ce que j'ai fait cette semaine | Lien vers mes commits |
| --- | --- | --- |
| Aadoud Anass | T20 MLflow (runs, registre, seuils, champion) ; T22 secrets Compose, configuration contrôlée, conteneurs durcis, hadolint et Trivy ; T13 (2/2) démonstration, README final, version 1.0.0 et tag ; correctif de l'exécutable (partie 23, issue #24) | [074ebb7](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/074ebb7), [ca0bec0](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/ca0bec0), [11ea9e5](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/11ea9e5) |
| Gouraguine Zakaria | T19 DVC (données, pipeline, paramètres, expériences) et correction du test DVC ; T21 Docker multi-étapes ; T12 mesure finale reliée au champion ; T13 (1/2) compte rendu final | [33f5f59](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/33f5f59), [93405c1](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/93405c1), [02add6a](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/02add6a), [a83b0fa](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/a83b0fa), [0236522](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/0236522) |

Issues #17 à #23 (et #24 pour le correctif), chacune fermée par le commit de son responsable ; les parties ont alterné entre les deux membres.

## 7. État du dépôt

- [x] Code, tests, README, `Dockerfile`, `docker-compose.yml`, `dvc.yaml`, `params.yaml` à jour
- [x] CI verte sur `main` ; Release `v1.0.0` publiée
- [x] Mesure finale et compte rendu dans le dépôt (`models/eval_independant.json`, `models/mesure_finale.json`, `docs/RAPPORT.md`)
- [x] Démonstration écrite et chronométrée (`docs/DEMO.md`)
- [x] Commits des deux membres, chacun sur ses tâches
- [x] Exécutable corrigé dans la Release `v1.0.0` (partie 23)
- [x] Fiches de suivi des semaines 2 à 4 dans `docs/suivi/` (partie 23)
- [ ] Pull requests relues : non, push direct sur `main`

## 8. Risques et points de blocage

| Risque ou blocage | Ce qui s'est passé ou ce que nous ferons | Qui surveille |
| --- | --- | --- |
| Trivy : 11 vulnérabilités critiques dans l'image | Bibliothèques verrouillées mises à jour, correctifs Debian dans l'image : 0 critique ou haute corrigeable ; le modèle reste identique (même empreinte de prédictions) | Aadoud Anass |
| `strip` des bibliothèques cassait NumPy dans l'image | Bibliothèques internes exclues ; test d'import ajouté dans la construction | Gouraguine Zakaria |
| Test DVC rouge après un clone (données suivies absentes) | Corrigé ([93405c1](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/93405c1)) | Gouraguine Zakaria |
| **Exécutable 1.0.0 sans interface** (`ImportError: cannot import name 'composants'`), signalé le 06/12 | Cause : la recette PyInstaller cherchait les modules en important le paquet, que la CI n'installe pas ; la CI ne testait que `/_stcore/health`. Correctif : liste des modules lue dans les fichiers, construction arrêtée s'il en manque un, test ajouté ; exe reconstruit et vérifié (connexion, message VPN → KB-NET-01). À pousser (partie 23) et zip à remplacer dans la Release | Aadoud Anass |
| Trois cibles non atteintes | Limites écrites dans le compte rendu ; pistes classées par priorité (règle sur l'ampleur des pannes, exemples de sécurité sans mot-clé, hors sujet) | Gouraguine Zakaria |

## 9. Engagements avant la soutenance

| Engagement | Responsable | Comment on saura que c'est fait |
| --- | --- | --- |
| Pousser la partie 23 et remplacer l'exécutable de la Release `v1.0.0` | Aadoud Anass | CI verte (job `exe` : « 43 modules du projet inclus ») ; le zip de la Release ouvre la page de connexion |
| Compte rendu PDF, diapositives et fiches de suivi dans le dépôt, 48 heures avant la soutenance | Aadoud Anass et Gouraguine Zakaria | Fichiers présents sur `main` |
| Démonstration en direct sur l'application conteneurisée (`docker compose up`), l'exécutable en plan B ; chacun répond seul à au moins une question | Anass (démo), Zakaria (mesures) | Répétition chronométrée sous 12 minutes de démonstration |

## Cadre réservé à l'enseignant

| Critère | Part des points | Note |
| --- | --- | --- |
| F1. Livrable de la semaine (rubriques 3 et 4) | la moitié |  |
| F2. Fiche tenue et honnête : écarts et blocages (rubriques 2, 5 et 8) | un quart |  |
| F3. Contribution par membre (rubriques 6 et 7) | un quart |  |
| **Total** |  |  |

Commentaire :
