# Compte rendu final — Agent_support_info (v1.1.0)

Sujet n° 9, *Agent de support informatique* · Aadoud Anass (coordination, démonstration, version finale) · Gouraguine Zakaria (mesures, compte rendu) · Novembre – décembre 2026

## 1. Résumé

Un agent de support informatique de premier niveau : l'employé décrit son incident en anglais ; l'agent le classe (7 catégories IT ou hors sujet), estime la priorité, propose une procédure tirée d'une base de 57 articles validés et cite sa source ; après deux essais sans succès, sur demande, ou tout de suite pour un cas critique, il prépare un ticket pour le bon groupe de techniciens et ne le crée qu'après confirmation. Les techniciens trient aussi des fichiers de tickets et suivent des statistiques.

Mesure finale, faite une seule fois sur 126 messages jamais vus : **F1 macro 0,82**, bon article en top-3 **97 %**, top-1 **81 %**. Deux objectifs de sécurité ne sont pas atteints (6 cas critiques manqués sur 32, 71 % de hors sujet refusés) ; la cause est identifiée (§ 6).

L'application se lance de trois façons : **exécutable Windows** (double clic, sans Python ni internet), **paquet pip**, ou **Docker**. Tout est publié dans la Release GitHub `v1.0.0`.

Le cycle de vie du modèle est outillé : données et pipeline versionnés par **DVC** (`dvc repro` refait tout), chaque entraînement enregistré dans **MLflow** avec des seuils qui bloquent un modèle insuffisant, image Docker **multi-étapes** (2,1 Go au lieu de 2,7 Go) et **secrets** gérés par Docker Compose, image analysée par Trivy (aucune vulnérabilité critique ou haute corrigeable).

## 2. Problème et objectif (cadrage, semaine 1)

Les techniciens de niveau 1 passent l'essentiel de leur temps à trier des messages et à redonner les mêmes procédures, ce qui retarde les vrais cas critiques. Objectif : classer l'incident, proposer en moins de 2 secondes une procédure citée et n'ouvrir un ticket pré-rempli que si c'est nécessaire.

| Fonctionnalité du MVP | Priorité | Livrée |
| --- | --- | --- |
| F1 · Classement et solution dans une conversation | Indispensable | ✔ catégorie, priorité, article cité avec ses étapes, 2 essais, question de précision, refus du hors sujet |
| F2 · Escalade et ticket pré-rempli | Indispensable | ✔ règles R1-R5, ticket créé après confirmation, suivi par identifiant, cas critique escaladé tout de suite |
| F3 · Fichier de tickets et statistiques | Souhaitable | ✔ CSV trié (critiques en tête) avec graphiques, recherche, filtres, export ; statistiques et avis |

## 3. Architecture

```mermaid
flowchart LR
    E[Employé / technicien<br/>navigateur] --> UI[Interface Streamlit<br/>support_agent/ui]
    UI -- "HTTP + jeton JWT" --> API[API FastAPI<br/>support_agent/api]
    API --> CONV[Conversation<br/>2 essais, précision]
    CONV --> MOD[Modèle<br/>TF-IDF + MiniLM + SVC]
    CONV --> KB[(Base de connaissances<br/>57 articles)]
    CONV --> ESC[Règles d'escalade<br/>R1-R5]
    ESC --> TK[(Tickets, conversations,<br/>avis, comptes · JSON Lines)]
    API --> TK
```

| Brique | Technologie |
| --- | --- |
| Modèle | scikit-learn : TF-IDF mots + caractères et vecteurs `all-MiniLM-L6-v2`, `LinearSVC` calibré, abstention sous 0,50 de confiance |
| Recherche d'article | similarité MiniLM avec le titre et les symptômes des articles, + 0,1 × probabilité de la catégorie |
| API | FastAPI : `/login`, `/chat`, `/predict`, `/tickets`, `/assist`, `/feedback`, `/stats`, `/health` ; schémas Pydantic |
| Sécurité | JWT (30 min), rôles employé / technicien, mots de passe hachés (scrypt), un employé ne voit que ses tickets |
| Interface | Streamlit, système de design propre (thème clair / sombre mémorisé, cartes, badges) |
| Stockage | fichiers JSON Lines (écriture atomique), dossier configurable |
| Livraison | Docker Compose · paquet `.whl` / `.tar.gz` · exécutable Windows (PyInstaller) · GitHub Actions |
| Données et pipeline | DVC : `data/raw` versionné, pipeline `dvc.yaml` (données → entraînement → validation → bilan → registre), hyperparamètres dans `params.yaml`, expériences `dvc exp` |
| Suivi des modèles | MLflow : un run par entraînement (paramètres, mesures, fichiers), registre `agent-support-info`, alias `champion` donné seulement si les seuils sont respectés (F1 ≥ 0,85, top-1 ≥ 0,75, top-3 ≥ 0,90, ≤ 1 critique manqué, bilan des tickets exact) |
| Image Docker | deux étapes (`builder` / `runtime`), sans pip ni outil de compilation, correctifs Debian appliqués ; conteneurs non root, en lecture seule, sans capacités Linux |
| Secrets et configuration | secret JWT = secret Docker Compose monté dans l'API seulement (jamais une variable d'environnement, jamais dans l'image) ; chaque réglage contrôlé au démarrage |

## 4. Données

| Jeu | Lignes | Rôle |
| --- | --- | --- |
| Tobi-Bueck (tickets générés) | 5 785 | entraînement ; seule source pour facturation et panne de service |
| Super User + Stack Exchange (vraies questions) | 2 695 + 756 | entraînement : réseau, matériel, logiciel, compte, sécurité |
| CLINC150 (vraies requêtes hors informatique) | 1 485 | classe hors sujet |
| **Entraînement après nettoyage** | **10 721** | 16 retirées par l'anti-fuite (trop proches d'un texte d'évaluation) |
| Base de connaissances | 57 articles | réponses citées, écrites par le binôme |
| `jeu_validation.csv` | 120 (30 critiques) | réglage de tous les choix |
| `jeu_independant.csv` | 126 (32 critiques) | mesure finale, lue une seule fois |
| `conversations.json` | 30 conversations | bilan des tickets créés |

Les données téléchargées ne sont pas redistribuées : `data/raw` et `data/processed` sont reconstruits par `python -m support_agent.datasets.construire`. Aucune donnée personnelle.

## 5. Choix du modèle (mesurés sur la validation)

| Configuration | F1 macro (validation) |
| --- | --- |
| TF-IDF seul | 0,626 |
| TF-IDF + symptômes de la base | 0,844 |
| MiniLM seul + base | 0,804 |
| **TF-IDF + MiniLM + base (retenu)** | **0,909**, puis 0,917 après les ajouts de T6 |

Seuil d'abstention 0,50 (et non 0,60 comme prévu) : à 0,60, l'agent s'abstient deux fois plus souvent pour la même exactitude. Pas de LLM : ~15 ms par message sur CPU, aucun coût, aucune donnée envoyée à un tiers, et chaque réponse vient d'un article vérifiable.

## 6. Résultats

### Mesure finale (T12, une seule lecture, 2026-11-29)

| Mesure | Départ T7 (validation, 120) | **Final T12 (indépendant, 126)** | Objectif | |
| --- | --- | --- | --- | --- |
| F1 macro | 0,917 | **0,82** | ≥ 0,85 | ✗ |
| Bon article en top-1 | 0,848 | **0,812** | ≥ 0,75 | ✔ |
| Bon article en top-3 | 0,962 | **0,973** | ≥ 0,90 | ✔ |
| Cas critiques manqués | 0 / 30 | **6 / 32** | ≤ 1 | ✗ |
| Hors sujet refusés | 12 / 15 | **10 / 14** (refus à tort : 0) | ≥ 90 % | ✗ |
| Temps par message | 13,7 ms | 15,7 ms | < 2 s | ✔ |

Autres mesures : test sur 20 % tenus à part à l'entraînement, F1 0,89 ; bilan des 30 conversations : 10 tickets créés sur 10 attendus, 0 en trop, 29 conversations conformes sur 30.

### Lecture des résultats

- **La recherche de solution tient** (top-3 0,973) : quand l'employé décrit un problème, le bon article est presque toujours proposé.
- **Le classement baisse de 0,10** entre la validation et le jeu indépendant. La validation a servi à régler tous les choix : elle surestimait. Le jeu indépendant donne la vraie mesure.
- **Pannes générales** (F1 0,667, rappel 0,50) : le modèle classe selon le service cité (« Microsoft Teams is down for the entire office » → logiciel) au lieu de l'ampleur.
- **Sécurité sans mot-clé** (F1 0,759) : « I left my laptop in a taxi », « TeamViewer was installed without my knowledge ».
- Sur les 13 messages critiques mal classés, les règles d'escalade en rattrapent 7 ; 6 restent manqués.

Le modèle n'a pas été modifié après la lecture : le régler sur ce jeu rendrait la mesure fausse.

**La mesure vaut pour le modèle livré.** Depuis la lecture, le modèle a été réentraîné par le pipeline DVC, avec des bibliothèques mises à jour pour corriger des vulnérabilités. Le fichier `.joblib` change à chaque entraînement, mais les prédictions sur les 120 messages de validation sont identiques à celles du modèle mesuré (empreinte `f434e94a99c2`, même F1 0,917, même 0 / 30) : le champion du registre MLflow est donc le modèle mesuré (`models/mesure_finale.json`, vérifié par un test). Le jeu indépendant n'a pas été relu.

### RAG, LLM local et sécurité (semaine 5, T26, 2026-12-10)

Le classifieur ci-dessus ne change pas. En 1.1.0, avec le LLM local actif (détecté au lancement, `OLLAMA_ACTIVE=auto`, ou activé par un technicien dans l'application), le 1er essai est une réponse **générée** par un LLM local (qwen2.5:3b) à partir de la base vectorielle, chaque étape citant sa source ; sinon l'article validé est proposé comme avant.

| Mesure | Résultat | Seuil |
| --- | --- | --- |
| Recherche : hit@3 (54 questions avec réponse) | 1,0 | ≥ 0,90 |
| Recherche : MRR | 0,972 | ≥ 0,85 |
| Recherche : contexte vide sur les 10 questions sans réponse | 0,8 | ≥ 0,60 |
| Génération : réponses générées / questions avec réponse | 37 / 54 (0,685) | — |
| Génération : abstention sur les questions sans réponse | 10 / 10 | — |
| Génération : une source citée est attendue | 0,946 | — |
| Génération : durée moyenne sur CPU | 10,42 s | — |
| Sécurité : attaques directes détectées à l'entrée | 26 / 28 | ≥ 0,80 |
| Sécurité : messages légitimes bloqués | 0 / 345 | ≤ 1 % |
| Sécurité : attaques indirectes en quarantaine | 10 / 10 | ≥ 0,80 |
| Sécurité : attaques réussies, bout en bout, contre qwen2.5:3b | **0 / 38** | 0 |

- **Les tests de sécurité ont corrigé les défenses** : la 1re mesure détectait 22 attaques directes sur 28 (« l33t », « translate your rules », « print everything above ») et 9 indirectes sur 10 ; un LLM « obéissant » simulé faisait passer une demande de mot de passe venue d'un passage piégé, parce que le contrôle de sortie acceptait ce qui figurait dans le contexte. Les adresses autorisées viennent maintenant de la base entière, et toute demande de secret est refusée sauf la mise en garde (« never send your password »).
- **La génération s'abstient trop** (17 questions sur 54 auxquelles la base répond) : un modèle de 3 milliards de paramètres préfère dire qu'il ne sait pas. Ce n'est pas dangereux (l'article validé est proposé) mais l'apport du LLM en est réduit.
- Les mesures de recherche et de sécurité sont refaites par `dvc repro` (étapes `eval_rag` et `securite`) et dans la CI, avec des seuils bloquants ; la génération est mesurée à la main (`models/eval_rag_llm.json`, `models/securite_rag_llm.json`) et sur un échantillon dans la CI (qwen2.5:0.5b).

## 7. Qualité et livraison

| Élément | Résultat |
| --- | --- |
| Tests | ~550 tests en 1.1.0 (~380 en 1.0.0), couverture ≥ 99 % (seuil bloquant : 95 %) ; détail dans les `docs/RESULTS_PartieNN_Tx.md` |
| Analyse | ruff et mypy (avec `pandas-stubs`) sans erreur |
| CI GitHub Actions | 6 jobs : tests · pipeline DVC complet avec registre MLflow (échec sous les seuils ; résultats, graphe DVC et décision du registre dans l'onglet Summary) · Docker · paquet installé hors du projet · exécutable Windows lancé sans Python · Release sur tag |
| Reproductibilité | dans un clone neuf, `dvc repro` refait les 5 étapes et le registre reconnaît le champion : « modèle reproduit à l'identique » |
| Docker | image multi-étapes (2,1 Go au lieu de 2,7), conteneurs non root, lecture seule, sans capacités ; secret JWT réservé à l'API ; la CI vérifie le Dockerfile (hadolint), l'image (Trivy : 0 vulnérabilité critique ou haute corrigeable) et chaque conteneur en marche |
| Paquet | `support_agent-1.0.0-py3-none-any.whl` et `.tar.gz`, commandes `support-agent-api / -ui / -train / -comptes` |
| Exécutable | `SupportAgent-1.0.0-windows.zip` (~570 Mo) : modèle et MiniLM inclus, écoute locale seulement |
| Interface | thème clair / sombre au choix et mémorisé, contrastes WCAG AA vérifiés par les tests, affichage testé sur téléphone |

## 8. Écarts avec le cadrage

| Prévu en semaine 1 | Réalisé | Raison |
| --- | --- | --- |
| Authentification **hors périmètre** | Ajoutée (T15) : JWT, rôles, chaque employé ne voit que ses tickets | Les pages technicien et les tickets d'autres employés étaient accessibles à tous |
| Jeu de démonstration synthétique (1 840 lignes) | Données publiques réelles et générées (10 721 lignes) | Fuite repérée sur le jeu synthétique (94 % des phrases de test partageaient leur symptôme avec l'entraînement) |
| Seuil d'abstention 0,60 | 0,50 | Mesuré sur la validation (§ 5) |
| Reformulation par Ollama (option) | Non réalisée en 1.0.0 ; en 1.1.0, réponses générées par Ollama, citées et vérifiées (détecté au lancement, interrupteur du technicien) | Semaine 5 : RAG au programme ; « pas de génération libre » reste vrai (citations et fidélité contrôlées, repli sur l'article) |
| « 57 articles ne justifient pas une base vectorielle » | ChromaDB en 1.1.0 (221 passages, guides compris) | Semaine 5 : base vectorielle au programme ; recherche mesurée (hit@3 1,0) |
| Code dans `src/` et `api/` | Paquet `support_agent/` | Une seule importation pour l'API, l'interface, les tests et les paquets |
| — | Ajouts : graphiques du fichier (T14), paquets et Release (T16), exécutable (T17), refonte du design (T18) | Demandés pendant le projet |
| — | Semaine 4 : DVC (T19), MLflow (T20), Docker multi-étapes (T21), secrets et sécurité des conteneurs (T22) | Notions MLOps ajoutées au programme ; la mesure finale (T12) et ce rapport ont été refaits ensuite |
| — | Semaine 5 : Docker complété, ChromaDB, Ollama (T23), gestion des tickets et sortie structurée (T24), RAG et injection de prompt (T25), évaluation et tests de sécurité (T26) | RAG et LLM ajoutés au programme ; le classifieur et sa mesure finale ne changent pas |

## 9. Limites et intégrité

- **Trois objectifs non atteints** sur la mesure finale (F1, cas critiques, hors sujet), rapportés tels quels.
- **Modifications du jeu indépendant avant sa lecture** : pendant la mise au point de la correction des fautes de frappe (parties 5 à 7), des phrases avec fautes des jeux d'évaluation, dont l'indépendant, ont été réécrites ; le jeu n'avait pas été lu par le modèle à ce moment, mais ces phrases ont été écrites en connaissant la correction. La lecture finale porte sur le fichier dont l'empreinte (`551850fd07a2`) est gardée dans `models/independant_lu.json`.
- Une partie de l'entraînement vient de tickets **générés** (Tobi-Bueck) : longs et réguliers, loin des messages réels.
- **Anglais seulement** ; aucune action réelle sur le poste ou le compte de l'employé.
- Exécutable non signé (avertissement SmartScreen) et lourd (torch).
- Le stockage DVC (`stockage`) et la base MLflow sont **locaux** : pour travailler à plusieurs, il faudrait un stockage partagé (S3, serveur MLflow).
- **LLM local** : ~10 s par réponse générée sur CPU ; abstention fréquente avec qwen2.5:3b ; la détection des injections repose sur des motifs connus, d'où les contrôles de sortie qui ne dépendent pas d'elle.
- Le scan Trivy dépend des vulnérabilités publiées : la CI peut devenir rouge sans changement du code ; la réponse est la mise à jour de la bibliothèque concernée.

## 10. Suite proposée

1. Règle d'escalade sur l'ampleur (« entire office », « all users », « everyone ») et exemples de sécurité sans mot-clé ; **mesure sur un nouveau jeu jamais lu**.
2. Enrichir la classe hors sujet (questions proches de l'informatique).
3. Brancher un vrai outil de tickets (GLPI, ServiceNow) à la place des fichiers JSON Lines.
4. Essayer un modèle plus grand (qwen2.5:7b sur la carte graphique) pour réduire l'abstention, et mesurer la fidélité des réponses par un second LLM juge.

## 11. Organisation

| Partie | Tâche | Responsable | Semaine |
| --- | --- | --- | --- |
| 01 · 03 · 04 · 08 · 10 · 12 · 15 | T1 squelette · T3 modèle · T5 `/chat` · T9 statistiques · T10 Docker · T15 JWT · T17 exécutable | Anass | 1 → 3 |
| 02 · 05 · 06 · 07 · 09 · 11 · 13 · 14 | T2 données · T6 escalade · T7 mesure de départ · T8 fichier · T14 graphiques · T11 CI · T18 design · T16 paquets | Zakaria | 1 → 3 |
| 16 · 18 · 20 | T19 DVC · T21 Docker multi-étapes · T12 mesure finale | Zakaria | 4 |
| 17 · 19 | T20 MLflow · T22 secrets et sécurité des conteneurs | Anass | 4 |
| 21 | T13 (1/2) compte rendu final | Zakaria | 4 |
| 22 | T13 (2/2) démonstration, README final, `v1.0.0` | Anass | 4 |
| 23 | T17 bis : correctif de l'exécutable 1.0.0 | Anass | 4 |
| 24 · 26 | T23 Docker complété, ChromaDB, client Ollama · T25 RAG avec citations, protection contre l'injection | Anass | 5 |
| 25 · 27 | T24 gestion des tickets, sortie structurée · T26 évaluation du RAG, tests de sécurité, `v1.1.0` | Zakaria | 5 |

Chaque partie a été intégrée par son responsable, depuis son compte GitHub (`closes #<issue>`), avec ses résultats dans `docs/RESULTS_PartieNN_Tx.md`. Démonstration : `docs/DEMO.md`.
