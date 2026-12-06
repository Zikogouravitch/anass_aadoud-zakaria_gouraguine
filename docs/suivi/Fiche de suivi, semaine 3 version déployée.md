# Fiche de suivi, semaine 3 : version déployée (L3)

Période couverte : du 23/11/2026 au 29/11/2026 · fiche rédigée le 06/12/2026, à partir de l'historique Git et des fichiers `docs/RESULTS_PartieNN_Tx.md`

## Mode d'emploi

Une seule fiche par groupe, relue par chaque membre ; chaque membre valide sa ligne de la rubrique 6. Les chiffres viennent des fichiers du dépôt et peuvent être recalculés par les commandes indiquées.

## 1. Identification

| Élément | Réponse |
| --- | --- |
| Groupe | Aadoud Anass (anass0031) & Gouraguine Zakaria (Zikogouravitch) |
| Projet | Agent_support_info : agent de support informatique de premier niveau (sujet 9) |
| Dépôt | https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine |
| Livrable de la semaine (L3) | MVP complet (F1, F2, F3), conteneurisé, CI au vert, installable hors de la machine de l'équipe |
| Tags Git | `v0.14.0` ([10f52f5](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/10f52f5), paquets) et `v0.15.0` ([d541dc0](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/d541dc0), exécutable) : Releases GitHub publiées par la CI |

## 2. Relecture des engagements de la semaine 2

| Engagement pris en semaine 2 | Responsable | Tenu ? | Preuve |
| --- | --- | --- | --- |
| Onglet fichier et `/assist` (T8) ; onglet Statistics, `/stats`, `/feedback` (T9) | Zakaria (T8), Anass (T9) | Oui | [28c15f4](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/28c15f4) : `jeu_validation.csv` → 120 lignes triées en 1,1 s, critiques en tête, 30 / 30 critiques attendus signalés ; [c7f8cce](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/c7f8cce) : `/stats` après 3 tickets (dont 1 critique) |
| `docker compose up` lance l'API et l'interface (T10) | Aadoud Anass | Oui | [fead31d](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/fead31d) : `api` et `ui` `healthy`, `/health` → `ok`, conteneurs sans root |
| CI qui entraîne le modèle et construit l'image (T11) | Gouraguine Zakaria | Oui | [e355341](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/e355341) : jobs `tests`, `modele` (résultats dans Summary), `docker` ; seuil de couverture 95 % bloquant vérifié |

## 3. Livrable de la semaine : ce qui se démontre

| Fonction | Démonstration |
| --- | --- |
| F1 et F2 | Conversation, solution citée, 2 essais, escalade, ticket confirmé et suivi (semaine 2), maintenant dans Docker |
| F3 fichier | « A file of tickets » : dépôt d'un CSV, tri critiques en tête, graphiques par catégorie et par priorité, recherche, filtres, export |
| F3 statistiques | « Statistics » : conversations, taux de résolution, tickets par catégorie, priorité, statut et groupe, avis des employés |
| Lancement en une commande | `docker compose up --build` (API :8000, interface :8501) ; `docker compose --profile train run --rm train` entraîne le modèle dans un volume |
| Hors de la machine de l'équipe | `pip install support_agent-0.15.0-py3-none-any.whl` puis `support-agent-api` / `support-agent-ui` ; exécutable Windows `SupportAgent.exe` (double clic, sans Python) ; tout dans les Releases |
| Comptes | Connexion obligatoire (JWT) ; rôles employé et technicien ; un employé ne voit que ses tickets |

## 4. Résultats mesurés

| Mesure | Résultat | Commande ou fichier |
| --- | --- | --- |
| Tests | 315 tests verts, couverture 99,74 % (seuil bloquant 95 %), ruff et mypy sans erreur | `pytest --cov=support_agent` |
| Modèle reconstruit par la CI | 10 721 lignes (16 retirées par l'anti-fuite) ; test 20 % : F1 0,89 ; validation : F1 0,917, top-1 0,848, top-3 0,962 | job `modele`, onglet Summary |
| Bilan des 30 conversations | 10 tickets sur 10 attendus, 0 en trop | `python -m support_agent.bilan_tickets` |
| Tri d'un fichier | 120 lignes en 1,1 s (~9 ms par ligne) | `POST /assist/csv` |
| Image Docker | 2,7 Go (torch CPU) ; reconstruction après un changement de code : 4 s | `docker compose build` |
| Exécutable | zip de 566 Mo ; modèle chargé en 24 s sans Python | job `exe` |

**Mesure finale (T12)** : `jeu_independant.csv` (126 messages) a été lu **une seule fois**, le 29/11/2026 (empreinte `551850fd07a2`, trace `models/independant_lu.json`) : F1 macro 0,82 ; top-1 0,812 ; top-3 0,973 ; 6 cas critiques manqués sur 32 ; 10 hors sujet refusés sur 14. Ces chiffres n'ont pas été poussés cette semaine : la semaine 4 a ajouté DVC, MLflow, Docker multi-étapes et les secrets, qui réentraînent le modèle. La mesure a été poussée en semaine 4, reliée au modèle livré (voir la fiche de la semaine 4).

## 5. Écarts avec le cadrage

| Prévu | Réalisé | Raison |
| --- | --- | --- |
| Authentification **hors périmètre** (fiche 1) | Ajoutée (T15) : comptes, mots de passe hachés, JWT, rôles | Sans elle, les pages technicien et les tickets des autres employés étaient accessibles à tous |
| Interface Streamlit simple | Refonte du design (T18) : thème clair / sombre mémorisé, contrastes WCAG AA vérifiés par les tests | Lisibilité de la démonstration |
| Non prévu | Graphiques du fichier (T14), paquets `.whl` / `.tar.gz` et Releases (T16), exécutable Windows (T17) | Installer l'application hors de la machine de l'équipe, en une commande |
| Mesure finale, rapport et `v1.0.0` en semaine 3 | Mesure faite le 29/11, poussée en semaine 4 ; rapport et `v1.0.0` en semaine 4 | Une semaine 4 a été ajoutée au programme (DVC, MLflow, Docker multi-étapes, secrets) ; les tâches T19 à T22 passent avant la publication de la mesure |
| Hors sujet ≥ 90 % (engagement d'amélioration en semaine 2) | Non amélioré : 71 % sur le jeu indépendant | Temps mis sur Docker, CI et livraison ; limite reportée telle quelle |

## 6. Travail réalisé en semaine 3

| Membre | Ce que j'ai fait cette semaine | Lien vers mes commits |
| --- | --- | --- |
| Aadoud Anass | T9 `/feedback`, `/stats`, onglet Statistics ; T10 Docker (Dockerfile, compose api + ui + train, volumes) ; T15 authentification JWT ; T17 exécutable Windows et job CI `exe`, puis sa correction | [c7f8cce](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/c7f8cce), [fead31d](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/fead31d), [c1cd8c0](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/c1cd8c0), [93d2e4d](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/93d2e4d), [d541dc0](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/d541dc0) |
| Gouraguine Zakaria | T8 `/assist` et onglet fichier ; T14 graphiques du fichier ; T11 CI (entraînement, Docker, Summary) ; T18 refonte du design ; T16 paquets `.whl` / `.tar.gz` et Release sur tag ; mesure finale lue le 29/11 | [28c15f4](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/28c15f4), [be8a25d](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/be8a25d), [e355341](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/e355341), [5398c6e](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/5398c6e), [10f52f5](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/10f52f5) |

Issues #8 à #16, chacune fermée par le commit de son responsable.

## 7. État du dépôt à la fin de la semaine

- [x] MVP complet : F1, F2, F3
- [x] `Dockerfile` et `docker-compose.yml` ; lancement en une commande
- [x] CI verte : tests, modèle, Docker, paquet, exécutable ; Releases `v0.14.0` et `v0.15.0` publiées par la CI
- [x] Dépendances figées (`requirements.lock`, `requirements-dev.lock`)
- [x] README à jour (installation, Docker, paquet, exécutable, comptes)
- [x] Commits des deux membres, chacun sur ses tâches (5 chacun)
- [ ] Pull requests relues : non, push direct sur `main` (voir rubrique 8)

## 8. Risques et points de blocage

| Risque ou blocage | Ce qui s'est passé ou ce que nous ferons | Qui surveille |
| --- | --- | --- |
| Job CI `exe` rouge au premier push (`tee` absent de Git Bash sous Windows) | Corrigé le jour même ([d541dc0](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/d541dc0)) ; Release `v0.15.0` publiée ensuite | Aadoud Anass |
| Image Docker lourde (2,7 Go, torch) | Accepté en semaine 3 ; réduction prévue en semaine 4 (image multi-étapes) | Gouraguine Zakaria |
| Commits regroupés le 29/11 et absence de pull requests | Chaque tâche est intégrée en une fois par son responsable, après ses tests ; à signaler à l'enseignant. Les issues et `closes #n` gardent la trace par tâche | Aadoud Anass |
| Mesure finale lue avant la fin des changements du modèle | Le jeu ne sera pas relu ; il faudra montrer que le modèle livré donne les mêmes prédictions que le modèle mesuré | Gouraguine Zakaria |

## 9. Engagements pour la semaine 4

| Engagement | Responsable | Comment on saura que c'est fait |
| --- | --- | --- |
| DVC : données et pipeline versionnés (T19) ; image Docker multi-étapes (T21) | Gouraguine Zakaria | `dvc repro` refait le pipeline dans un clone neuf ; image plus légère, sans pip, mesurée en CI |
| MLflow : runs, registre, seuils, alias `champion` (T20) ; secrets Compose et conteneurs durcis (T22) | Aadoud Anass | Un modèle sous les seuils fait échouer la CI ; le secret JWT n'est ni dans l'image ni dans une variable d'environnement ; Trivy sans vulnérabilité critique |
| Mesure finale reliée au modèle livré (T12), compte rendu, démonstration et `v1.0.0` (T13) | Zakaria (T12, rapport), Anass (démo, `v1.0.0`) | `models/mesure_finale.json` vérifié par un test ; Release `v1.0.0` publiée |

## Cadre réservé à l'enseignant

| Critère | Part des points | Note |
| --- | --- | --- |
| F1. Livrable de la semaine (rubriques 3 et 4) | la moitié |  |
| F2. Fiche tenue et honnête : écarts et blocages (rubriques 2, 5 et 8) | un quart |  |
| F3. Contribution par membre (rubriques 6 et 7) | un quart |  |
| **Total** | **10** |  |

Commentaire :
