# Fiche de suivi, semaine 2 : version minimale mesurée (L2)

Période couverte : du 17/11/2026 au 22/11/2026 · fiche rédigée le 06/12/2026, à partir de l'historique Git et des fichiers `docs/RESULTS_PartieNN_Tx.md`

## Mode d'emploi

Une seule fiche par groupe, relue par chaque membre ; chaque membre valide sa ligne de la rubrique 6. Les chiffres viennent des fichiers du dépôt (mesures JSON, résultats des tests) et peuvent être recalculés par les commandes indiquées.

## 1. Identification

| Élément | Réponse |
| --- | --- |
| Groupe | Aadoud Anass (anass0031) & Gouraguine Zakaria (Zikogouravitch) |
| Projet | Agent_support_info : agent de support informatique de premier niveau (sujet 9) |
| Dépôt | https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine |
| Livrable de la semaine (L2) | Version minimale qui fonctionne de bout en bout, mesurée sur le jeu de validation |
| Tag Git | `s2` (commit [53da185](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/53da185)) |

## 2. Relecture des engagements de la semaine 1

| Engagement pris en semaine 1 | Responsable | Tenu ? | Preuve |
| --- | --- | --- | --- |
| Code de l'agent dans le dépôt du groupe (README racine, `requirements.txt`, `.env.example`), `/chat` qui garde la conversation (T5) | Aadoud Anass | Oui | [5b76297](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/5b76297) (T1), [80284a7](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/80284a7) (T5) ; `tests/test_chat.py` : 37 tests, dont `test_incident_resolu_ne_cree_aucun_ticket` |
| Règles d'escalade et ticket pré-rempli via `/tickets` (T6) | Gouraguine Zakaria | Oui | [36918cb](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/36918cb) ; les 30 conversations donnent 10 tickets sur 10 attendus, 0 en trop |
| Mesure de départ sur la validation (T7) et script de description des données | Gouraguine Zakaria | Oui | [53da185](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/53da185) (T7, tag `s2`), [bd119fe](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/bd119fe) (`python -m support_agent.decrire`) |

## 3. Livrable de la semaine : ce qui se démontre

Parcours minimal prévu en semaine 1, démontré avec le vrai modèle (serveur uvicorn, `docs/RESULTS_Partie04_T5.md`) :

| Scénario | Résultat obtenu |
| --- | --- |
| « My VPN keeps disconnecting every 10 minutes » → pas résolu → pas résolu | `KB-NET-01` (essai 1), `KB-NET-03` (essai 2), puis brouillon de ticket `reseau`, motif `non_resolu_apres_essais` ; ticket **INC-00001** créé après confirmation et suivi par `GET /tickets/INC-00001` |
| Outlook → « It works now, thanks! » | `KB-SW-02`, conversation résolue, aucun ticket |
| Message vague → précision | question de précision, puis `KB-HW-01` |
| Phishing | escalade immédiate : `securite`, priorité haute, `KB-SEC-01` |
| « What is the best pizza in town? » | `hors_sujet`, refus poli |

Commande de démonstration : `python -m support_agent.predict "My VPN keeps disconnecting"` → `reseau` + `KB-NET-01`, puis l'onglet Chat de l'interface Streamlit.

## 4. Résultats mesurés (mesure de départ, L2)

`python -m support_agent.evaluer validation` → `models/eval_validation.json` (120 messages, vrai modèle) ; `python -m support_agent.bilan_tickets` pour les conversations.

| Critère de la semaine 1 | Cible | Mesure de départ | Atteint |
| --- | --- | --- | --- |
| F1 macro | ≥ 0,85 | **0,917** | oui (sur la validation) |
| Bon article en top-1 | ≥ 75 % | **84,8 %** | oui |
| Bon article en top-3 | ≥ 90 % | **96,2 %** | oui |
| Cas critiques manqués | ≤ 1 sur 30 | **0** | oui |
| Hors sujet refusés | ≥ 90 % | **12 / 15 (80 %)**, aucun refus à tort | **non** |
| Tickets des 30 conversations | 10 attendus, 0 en trop | 10 / 10, 0 en trop, 29 / 30 conversations conformes | oui |
| Temps de réponse | < 2 s | 13,7 ms par message (CPU) | oui |

Limite de ces chiffres : le jeu de validation sert aussi à régler le modèle ; il surestime. La vraie mesure sera faite **une seule fois** sur `jeu_independant.csv` (126 messages), déjà verrouillé par son empreinte.

Qualité du code à la fin de la semaine : 165 tests verts, couverture 99 %, ruff et mypy sans erreur, CI GitHub Actions verte.

## 5. Écarts avec le cadrage

| Prévu (fiche 1) | Réalisé | Raison |
| --- | --- | --- |
| Jeu de démonstration synthétique (1 840 lignes) pour l'entraînement | Sources publiques réelles ajoutées : Super User et Stack Exchange (questions courtes), CLINC150 (hors sujet), en plus de Tobi-Bueck : 10 680 lignes après nettoyage | Fuite repérée : 94 % des phrases de test partageaient leur symptôme avec l'entraînement ; les tickets Tobi-Bueck sont longs, loin des messages d'une conversation |
| Seuil d'abstention 0,60 | 0,50 | À 0,60, l'agent s'abstient sur 20 % des messages contre 9 %, pour la même exactitude (0,927) des réponses données |
| Code dans `src/` et `api/` | Paquet unique `support_agent/` | Une seule importation pour l'API, l'interface et les tests |
| Reformulation par Ollama (option) | Abandonnée | Les articles cités suffisent ; aucune dépendance à un LLM |
| Hors sujet refusé à 90 % | 80 % sur la validation | Signalé ici ; à améliorer avant la mesure finale (exemples CLINC150 retravaillés) |

## 6. Travail réalisé en semaine 2

| Membre | Ce que j'ai fait cette semaine | Lien vers mes commits |
| --- | --- | --- |
| Aadoud Anass | T1 squelette exécutable (README, requirements verrouillés, `.env.example`, CI) ; T3 modèle TF-IDF + MiniLM et recherche d'articles ; T5 `/chat` (2 essais, précision, escalade proposée) et onglet Chat | [5b76297](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/5b76297), [6f17dda](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/6f17dda), [80284a7](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/80284a7) |
| Gouraguine Zakaria | T2 données réelles et jeux d'évaluation, script `decrire` ; T6 règles d'escalade R1 à R5, `/tickets`, onglet Track a ticket, bilan des 30 conversations ; T7 mesure de départ, jeu indépendant verrouillé, tag `s2` | [bd119fe](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/bd119fe), [36918cb](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/36918cb), [53da185](https://github.com/Zikogouravitch/anass_aadoud-zakaria_gouraguine/commit/53da185) |

Chaque tâche a son issue GitHub (#1 à #7), fermée par le commit (`closes #n`).

## 7. État du dépôt à la fin de la semaine

- [x] Le code de l'agent est dans le dépôt du groupe ; chaque membre a commité depuis son compte (3 commits chacun cette semaine)
- [x] README racine avec installation et lancement ; `requirements.lock` installable sur un clone neuf ; `.env.example`, aucun secret poussé
- [x] Parcours minimal de bout en bout : conversation, solution citée, escalade, ticket, suivi
- [x] Mesure de départ versionnée (`models/eval_validation.json`) et recalculable
- [x] CI verte (ruff, mypy, pytest, couverture ≥ 95 %)
- [x] Tag `s2` posé
- [ ] Pull requests relues : non. Après la semaine 1, chaque partie a été poussée directement sur `main` par son responsable (voir rubrique 8)

## 8. Risques et points de blocage

| Risque ou blocage | Ce qui s'est passé ou ce que nous ferons | Qui surveille |
| --- | --- | --- |
| Code développé en TP dans un dépôt séparé (risque « forte » de la semaine 1) | Levé : le code a été intégré tâche par tâche (T1 à T7), chacune par son responsable. Conséquence : les commits de la semaine sont regroupés le 21/11 | Aadoud Anass |
| Fuite entre entraînement et test | Levé : filtre anti-fuite (Jaccard ≥ 0,6) et test qui le vérifie ; jeux de validation et indépendant écrits à part | Gouraguine Zakaria |
| Hors sujet sous l'objectif (80 %) | Exemples hors sujet à revoir avant la mesure finale ; sans toucher au jeu indépendant | Gouraguine Zakaria |
| Docker pas encore écrit : chemin critique T10 → T11 → T12 | Dockerfile dès le début de la semaine 3 | Aadoud Anass |

## 9. Engagements pour la semaine 3

| Engagement | Responsable | Comment on saura que c'est fait |
| --- | --- | --- |
| Onglet « A file of tickets » et `/assist` (T8) ; onglet Statistics, `/stats` et `/feedback` (T9) | Zakaria (T8), Anass (T9) | Le dépôt de `jeu_validation.csv` affiche 120 lignes triées, critiques en tête ; `/stats` renvoie les compteurs après 3 tickets |
| Docker : `docker compose up` lance l'API et l'interface (T10) | Aadoud Anass | `curl /health` renvoie `ok` ; l'interface répond sur le port 8501 |
| CI qui entraîne le modèle et construit l'image Docker (T11) | Gouraguine Zakaria | Workflow vert sur `main`, résultats dans l'onglet Summary |

## Cadre réservé à l'enseignant

| Critère | Part des points | Note |
| --- | --- | --- |
| F1. Livrable de la semaine (rubriques 3 et 4) | la moitié |  |
| F2. Fiche tenue et honnête : écarts et blocages (rubriques 2, 5 et 8) | un quart |  |
| F3. Contribution par membre (rubriques 6 et 7) | un quart |  |
| **Total** | **10** |  |

Commentaire :
