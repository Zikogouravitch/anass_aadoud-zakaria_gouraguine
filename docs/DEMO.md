# Démonstration (T13) — scénario 1.3 en moins de 5 minutes

Présentateur : Aadoud Anass · Mesures et questions : Gouraguine Zakaria

Scénario joué et chronométré dans Chrome le 2026-12-05 avec la version 1.0.0 et le modèle champion du registre (`docs/demo/chronometrage.json`) : **70 s** de clics et de réponses de l'application pour les 13 étapes. Le reste des 5 minutes sert à expliquer. Les réponses ci-dessous sont celles obtenues ce jour-là (identiques à la première répétition du 2026-11-29 : mêmes prédictions).

## Avant de commencer (5 min avant, hors chrono)

| Vérification | Comment |
| --- | --- |
| Application lancée | **`SupportAgent.exe`** (aucun réseau nécessaire) ou, avec Docker, `python -m support_agent.gestion_secrets creer` (1re fois) puis `docker compose up` ; attendre « modèle chargé : oui » |
| Comptes | `employe` et `technicien` : mots de passe dans `%USERPROFILE%\.support_agent\comptes_demo.txt` (exe) ou `support-agent-comptes demo` |
| Données propres | dossier `tickets` vide : le 1er ticket sera `INC-00001` |
| Fichier pour l'étape 11 | `data/eval/jeu_validation.csv` à portée de main |
| Navigateur | zoom 100 %, thème clair, une seule fenêtre |
| Plan B | si l'exe ne démarre pas : `docker compose up` ; si rien ne marche : captures `docs/demo/01…13` |

## Le scénario

| # | Temps | Action | Ce qu'on montre (réponse obtenue) | Phrase clé |
| --- | --- | --- | --- | --- |
| 1 | 0:00 | Se connecter en `employe` | Accueil « How can I help you today? » avec 4 suggestions | « Chaque utilisateur a un compte ; l'employé ne voit que ses propres tickets. » |
| 2 | 0:20 | Taper **My VPN keeps disconnecting every 10 minutes** | Carte solution **KB-NET-01** « VPN disconnects or does not connect » : 5 étapes numérotées et « A technician is needed if… » ; badges **Network · 95 % · Medium** | « La solution vient toujours d'un article validé et cité, jamais d'un texte inventé. » |
| 3 | 1:00 | **Not solved** | 2e article **KB-NET-03** « No network or intranet not reachable » | « Deux essais avant d'escalader. » |
| 4 | 1:20 | **Not solved** | **Ticket draft** : Network, Medium, équipe Network, 1 business day, motif « not solved after the suggested solutions », articles essayés KB-NET-01 et KB-NET-03 | « Le ticket est pré-rempli, mais rien n'est envoyé sans confirmation. » |
| 5 | 1:40 | **Create ticket** | **INC-00001** créé, statut Open | |
| 6 | 1:50 | **Track this ticket** | Suivi : chronologie Open → In progress → Resolved → Closed, équipe, délai | « L'employé suit son ticket avec son numéro. » |
| 7 | 2:10 | **New conversation**, taper **I clicked a link in a phishing email and typed my password** | Escalade **immédiate** : **Security · 97 % · High · Critical**, Security team, **4 hours**, consignes KB-SEC-01 à appliquer tout de suite | « Un cas critique ne passe pas par les deux essais. » |
| 8 | 2:40 | **Create ticket** | **INC-00002** | |
| 9 | 2:50 | **New conversation**, taper **What is the best pizza in town?** | « Sorry, I can only help with IT problems… » · **Off-topic** | « Hors sujet refusé poliment. » |
| 10 | 3:05 | **Sign out**, se connecter en `technicien` | 4 pages : Chat, Track a ticket, **A file of tickets**, **Statistics** | « Le technicien a des droits en plus ; l'API refuse ces pages à l'employé (403). » |
| 11 | 3:20 | A file of tickets → déposer `jeu_validation.csv` | **120 tickets**, **32 critiques en tête**, 49 « need a technician », 12 hors sujet ; graphiques ; tableau avec recherche, filtres et export | « Un lot de tickets trié en quelques secondes, critiques d'abord. » |
| 12 | 3:50 | **Statistics** | Indicateurs (conversations, taux de résolution, tickets, avis) et graphiques par catégorie | |
| 13 | 4:10 | **Dark mode** | Toute l'application passe en sombre, choix gardé à la prochaine visite | |
| — | 4:20 | Conclure | « Mesure finale sur 126 messages jamais vus : F1 0,82 ; bon article en top-3 97 %. Deux objectifs non atteints, expliqués dans le rapport. » | |

## Questions probables (Zakaria)

| Question | Réponse courte |
| --- | --- |
| Pourquoi pas un LLM ? | Réponse en ~15 ms sur CPU, sans coût ni envoi de données ; chaque réponse vient d'un article validé, donc vérifiable. |
| Les résultats sont-ils fiables ? | Le jeu indépendant (126 messages) n'a été lu qu'une fois, après le réglage (trace `models/independant_lu.json`) : F1 0,82, plus bas que la validation (0,917) qui avait servi au réglage. |
| Que se passe-t-il pour un cas critique mal classé ? | Les règles d'escalade (mots-clés) en rattrapent une partie ; 6 sur 32 restent manqués sur le jeu indépendant : surtout les pannes générales (« for the entire office »). C'est la 1re amélioration prévue. |
| Comment savoir que le modèle livré est celui qui a été mesuré ? | Le pipeline DVC le reproduit dans un clone neuf, et le registre MLflow compare ses prédictions à celles du champion (`f434e94a99c2`) : identiques. Un modèle sous les seuils ne peut pas devenir champion, et la CI échoue. |
| Où est le secret qui signe les connexions ? | Dans un secret Docker Compose monté seulement dans l'API, jamais dans l'image ni dans une variable d'environnement ; la CI vérifie chaque conteneur. |
| Comment l'installer ? | Exécutable Windows (double clic), paquet `pip`, ou Docker ; tout est dans la Release `v1.0.0`. |
