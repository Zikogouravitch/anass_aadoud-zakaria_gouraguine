# Agent_support_info

Agent de support informatique de premier niveau : l'employé décrit son incident en anglais, l'agent donne la catégorie, la priorité et une procédure citée de la base de connaissances, puis escalade vers un technicien (ticket pré-rempli) si le problème n'est pas résolu ou s'il est critique.

- **Sujet** : n° 9 du catalogue, *Agent de support informatique*
- **Membres** : Aadoud Anass (`anass0031`, coordinateur) · Gouraguine Zakaria (`Zikogouravitch`)
- **Version** : 1.1.0 (RAG, LLM local, gestion des tickets ; notes : [`docs/releases/v1.1.0.md`](docs/releases/v1.1.0.md)) · **Compte rendu** : [`docs/RAPPORT.md`](docs/RAPPORT.md) · **Démonstration** : [`docs/DEMO.md`](docs/DEMO.md)
- **Dossier de cadrage** : [`docs/semaine1/`](docs/semaine1/README.md) · **Fiche de suivi** : [`docs/suivi/`](docs/suivi/) · **Résultats par partie** : `docs/RESULTS_PartieNN_Tx.md`

## Démarrage rapide

Tout est dans la Release GitHub **v1.1.0** (onglet *Releases* du dépôt).

| Je veux… | Comment | Détails |
| --- | --- | --- |
| L'essayer sur Windows, sans rien installer | décompresser `SupportAgent-1.1.0-windows.zip`, double clic sur `SupportAgent.exe` | [Exécutable Windows](#exécutable-windows-exe-sans-python) |
| L'installer avec Python | `pip install support_agent-1.1.0-py3-none-any.whl --extra-index-url https://download.pytorch.org/whl/cpu` | [Paquet](#installer-le-paquet-whl-sans-docker-ni-sources) |
| Le lancer en conteneurs | `python -m support_agent.gestion_secrets creer` puis `docker compose up --build` | [Docker](#avec-docker) |
| Reproduire le modèle | `dvc repro` (données, entraînement, validation, registre MLflow) | [DVC](#données-et-pipeline-versionnés-dvc) |
| Travailler sur le code | installation ci-dessous | [Installation](#installation) |

| Mesure finale (126 messages jamais vus, lus une seule fois) | Résultat | Objectif |
| --- | --- | --- |
| F1 macro | 0,82 | ≥ 0,85 ✗ |
| Bon article en top-1 / top-3 | 0,812 / 0,973 | ≥ 0,75 / ≥ 0,90 ✔ |
| Cas critiques manqués | 6 / 32 | ≤ 1 ✗ |

Elle vaut pour le modèle champion du registre MLflow (mêmes prédictions). Détail, causes et suite : [`docs/RAPPORT.md`](docs/RAPPORT.md) § 6.

## Installation

Python 3.11 ou plus récent.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1          # Linux / macOS : source .venv/bin/activate
pip install -r requirements-dev.lock   # versions exactes testées
pip install -e . --no-deps
copy .env.example .env               # Linux / macOS : cp .env.example .env
```

### Dépendances

| Fichier | Rôle |
| --- | --- |
| `requirements.txt` / `requirements-dev.txt` | Ce dont le projet a besoin (versions minimales) : on les modifie à la main |
| `requirements.lock` / `requirements-dev.lock` | **Versions exactes** de tous les paquets, dépendances indirectes comprises, testées sur Python 3.11 (Windows, Linux, macOS) : on installe depuis ces fichiers |

Après une modification de `requirements*.txt`, régénérer les locks :

```powershell
uv pip compile requirements.txt --universal --python-version 3.11 --index-strategy unsafe-best-match --emit-index-url -o requirements.lock
uv pip compile requirements-dev.txt --universal --python-version 3.11 --index-strategy unsafe-best-match --emit-index-url -o requirements-dev.lock
```

`torch` est installé en version **CPU** (index PyTorch) : pas de CUDA, plus léger en CI et dans Docker.

## Vérifier

```powershell
pytest --cov=support_agent   # tests ; échoue si la couverture passe sous 95 %
ruff check .          # style
mypy support_agent    # types
```

### Intégration continue (`.github/workflows/ci.yml`)

À chaque push sur `main` et à chaque pull request, cinq jobs ; un 6e publie la Release quand on pousse un tag `v*` :

| Job | Étapes |
| --- | --- |
| `tests` | installation depuis `requirements-dev.lock` (Python 3.11) → `ruff check .` → `mypy support_agent tests` (code avec l'API, et tests) → pytest avec couverture ≥ 95 % → rapport `coverage.xml` téléchargeable |
| `modele` (si `tests` passe) | construction des données → **entraînement du vrai modèle** → prototype `predict` → mesure sur la validation → bilan des 30 conversations → **tableau des résultats dans l'onglet Summary du run** ; échoue si un objectif tenu régresse (F1 ≥ 0,85, top-1 ≥ 75 %, top-3 ≥ 90 %, ≤ 1 critique manqué, 10 tickets attendus) ; modèle téléchargeable (artifact `modele`) |
| `docker` (si `tests` et `modele` passent) | construction de l'image → `docker compose up` → `api` et `ui` healthy → `/health` = `ok`, interface sur 8501, `/chat` = 503 sans modèle, utilisateur non root → modèle du job `modele` copié dans le volume → `/chat` répond `KB-NET-01` → journaux en cas d'échec → `docker compose down -v` |
| `paquet` (si `tests` et `modele` passent) | `python -m build` → `.whl` installé avec ses dépendances dans un environnement **vide** → depuis un autre dossier : compte créé, `support-agent-api` et `support-agent-ui` lancés, `/chat` répond `KB-NET-01` → tailles dans Summary → paquets téléchargeables (artifact `paquets`) |
| `exe` (Windows, si `tests` et `modele` passent) | PyInstaller avec le modèle entraîné et MiniLM → `SupportAgent.exe` lancé **sans Python** (PATH réduit à Windows) → modèle chargé, interface OK, connexion avec un compte de démo, `/chat` répond `KB-NET-01` → zip téléchargeable (artifact `exe`) |
| `release` (tag `v*` seulement, si `paquet`, `docker` et `exe` passent) | vérifie que le tag = la version (`support_agent/__init__.py`) → crée la Release GitHub avec le `.whl`, le `.tar.gz` et le zip de l'exécutable (`v0.*` : pré-version) ; seul job avec le droit d'écrire |

Les téléchargements et les vecteurs MiniLM sont gardés en cache entre les runs : seul le 1er run télécharge les données. Le jeu indépendant n'est jamais lu par la CI.

## Données

```powershell
python -m support_agent.datasets.construire   # télécharge les 3 sources et construit data/processed/entrainement.csv
python -m support_agent.decrire               # recalcule les chiffres du jeu de données
```

Sources, licences et méthode d'étiquetage : [`docs/donnees.md`](docs/donnees.md).

## Modèle

```powershell
python -m support_agent.train                                   # ≈ 3 à 5 min sur CPU, écrit models/support.joblib + models/metrics.json
python -m support_agent.predict "My VPN keeps disconnecting"    # -> reseau + KB-NET-01
python -m support_agent.predict --json "The printer is offline"
```

Méthode et choix mesurés : [`docs/modele.md`](docs/modele.md).

## Données et pipeline versionnés (DVC)

Le code est dans Git ; les données téléchargées (`data/raw`, 74 Mo) et le modèle (`models/support.joblib`) sont dans **DVC** : Git ne garde que leurs empreintes (`data/raw.dvc`, `dvc.lock`), les fichiers vont dans le remote.

```powershell
dvc pull                     # après un git clone : données + modèle, sans rien télécharger ni entraîner
dvc repro                    # refait seulement les étapes dont une dépendance a changé
dvc dag                      # graphe : data/raw.dvc -> donnees -> entrainement -> validation, bilan -> registre
dvc metrics show             # métriques de toutes les étapes
dvc push                     # après un nouveau modèle : l'envoyer au remote (puis git commit dvc.lock)
```

| Fichier | Rôle |
| --- | --- |
| `dvc.yaml` | Les 5 étapes : commande, dépendances (données, code), paramètres, sorties, métriques |
| `params.yaml` | Paramètres : `donnees.hors_sujet`, `modele.C`, `modele.seuil`, `modele.min_df` |
| `dvc.lock` | Empreintes exactes de chaque entrée et sortie du dernier `dvc repro` (dans Git) |
| `data/raw.dvc` | Empreinte des données téléchargées (53 fichiers) |
| `.dvc/config` | Remote par défaut `stockage` : le dossier `../agent-support-dvc`, à côté du dépôt |

Le jeu indépendant n'est **jamais évalué** par le pipeline (seule l'étape `donnees` lit ses textes, pour les retirer de l'entraînement) : sa mesure reste unique et manuelle.

**Expériences d'hyperparamètres** (sans modifier `params.yaml`) :

```powershell
dvc exp run -n c-0-5 -S modele.C=0.5
dvc exp show --only-changed  # tableau : paramètres et métriques de chaque expérience
dvc exp apply c-0-5          # garder une expérience (puis git commit)
```

**Remote partagé** entre les membres du binôme (le dossier local ne l'est pas) : par exemple DagsHub, gratuit :

```powershell
dvc remote add -d dagshub https://dagshub.com/<utilisateur>/<depot>.dvc
dvc remote modify --local dagshub auth basic
dvc remote modify --local dagshub user <utilisateur>
dvc remote modify --local dagshub password <jeton>   # --local : écrit dans .dvc/config.local, hors de Git
dvc push
```

## Suivi des modèles (MLflow)

L'étape `registre` du pipeline (`python -m support_agent.registre enregistrer`) fait, à chaque `dvc repro` ou `dvc exp run` :

1. un **run** MLflow (expérience `agent-support-info`) : paramètres de `params.yaml`, métriques (validation, test 20 %, bilan des conversations), fichiers de mesure, `params.yaml`, `dvc.lock`, et le modèle au format MLflow ;
2. une **version** du modèle `agent-support-info` dans le registre, étiquetée : empreinte des prédictions, commit Git, empreintes DVC des données et du modèle ;
3. la **vérification des seuils** : F1 ≥ 0,85 · top-1 ≥ 0,75 · top-3 ≥ 0,90 · au plus 1 cas critique manqué · 10 tickets corrects, aucun en trop. Sinon la commande échoue, donc `dvc repro` et la CI échouent ;
4. la **comparaison avec le champion** (alias `champion`) :

| Décision | Quand |
| --- | --- |
| `champion` | 1er modèle qui respecte les seuils, ou mêmes prédictions que `models/champion.json` |
| `identique` | mêmes prédictions que le champion (empreinte des prédictions sur la validation) |
| `challenger` | F1 de validation meilleur d'au moins 0,01 : alias `challenger`, à promouvoir à la main |
| `moins_bon` | respecte les seuils sans faire mieux que le champion |
| `rejete` | ne respecte pas les seuils |

```powershell
mlflow ui --backend-store-uri sqlite:///mlflow.db       # http://localhost:5000 : runs, métriques, versions, alias
python -m support_agent.registre champion                # le champion (models/champion.json)
python -m support_agent.registre promouvoir --version 4 --raison "F1 meilleur"   # l'ancien prend l'alias « precedent »
```

- Une version n'est promue que si elle respecte les seuils **et** si ses paramètres sont ceux de `params.yaml` : l'application (API, Docker, paquet, exécutable) sert toujours le modèle du pipeline. Pour adopter un challenger : `dvc exp apply <nom>`, `dvc repro`, puis `promouvoir`.
- `models/champion.json` (dans Git) est la trace portable du champion ; `mlflow.db` et `mlartifacts/` restent sur chaque PC (ignorés par Git). Sur un autre PC ou dans la CI, une base neuve reconnaît le champion par ses prédictions (« modèle reproduit »).
- Serveur partagé (DagsHub par exemple) : `MLFLOW_TRACKING_URI=https://dagshub.com/<utilisateur>/<depot>.mlflow` avec `MLFLOW_TRACKING_USERNAME` et `MLFLOW_TRACKING_PASSWORD`.
- Recréer sa base locale après un `git clone` : `python -m support_agent.registre enregistrer` (15 s), puis `mlflow ui`.

## API et interface

```powershell
uvicorn support_agent.api.main:app --port 8000    # API : http://localhost:8000/docs (modèle préchargé en ~30 s)
streamlit run support_agent/ui/app.py             # interface : http://localhost:8501
```

| Route | Rôle |
| --- | --- |
| `GET /health` | État de l'API et du modèle (toujours ouverte) |
| `POST /login` | Connexion : `{"nom": "...", "mot_de_passe": "..."}` → jeton JWT, nom, rôle |
| `POST /predict` | Classement seul d'un message : catégorie, priorité, articles |
| `POST /chat` | Un tour de conversation : `{"message": "..."}` puis `{"conversation_id": "...", "action": "resolu" \| "non_resolu" \| "technicien" \| "confirmer_ticket" \| "annuler"}` ou une réponse libre |
| `POST /tickets` | Crée le ticket pré-rempli d'une conversation après confirmation : `{"conversation_id": "..."}` → `INC-00001` |
| `GET /tickets/{id}` | Suivi d'un ticket |
| `GET /tickets?statut=ouvert` | Liste pour les techniciens, cas critiques en tête ; filtres T24 : `assigne=bob`, `non_assignes=true`, `en_retard=true` |
| `PATCH /tickets/{id}` | Mise à jour par un technicien : `{"assigne": "bob", "statut": "en_cours" \| "resolu" \| "ferme", "note": "..."}` ; transitions contrôlées, note obligatoire pour résoudre ou fermer (409 sinon) |
| `GET /mes-tickets` | T24 : les tickets de l'utilisateur connecté |
| `POST /tickets/{id}/commentaires` | T24 : `{"texte": "..."}`, par l'employé (ses tickets) ou un technicien |
| `POST /tickets/{id}/rouvrir` | T24 : l'employé rouvre SON ticket résolu depuis moins de 7 jours : `{"raison": "..."}` |
| `GET /tickets/export.csv` | T24 : tous les tickets en CSV (technicien) |
| `POST /assist` | Classe un lot de messages `{"textes": [...]}` et le trie : cas critiques en tête, hors sujet à la fin |
| `POST /assist/csv` | Même traitement pour un fichier CSV envoyé tel quel (`Content-Type: text/csv`, 2 Mo et 2 000 lignes au plus) |
| `POST /feedback` | Avis de l'employé sur l'aide reçue : `{"conversation_id": "...", "utile": true, "commentaire": "..."}` |
| `GET /stats` | Statistiques : incidents par catégorie, taux de résolution par l'agent, tickets (catégorie, priorité, statut, groupe), avis |

### Connexion (JWT)

Chaque utilisateur se connecte avec son compte ; l'API répond par un jeton JWT valable 30 minutes (`JWT_DUREE_MINUTES`), à envoyer dans l'en-tête `Authorization: Bearer <jeton>`. Seuls `/health` et `/login` sont ouverts.

```powershell
python -m support_agent.comptes ajouter anass --role technicien   # demande le mot de passe (10 caractères au moins)
python -m support_agent.comptes demo                              # comptes « employe » et « technicien » de démo
python -m support_agent.comptes lister
```

| Route | Employé | Technicien |
| --- | --- | --- |
| `POST /login` | ouvert | ouvert |
| `/chat`, `/predict`, `POST /tickets`, `/feedback` | ses propres conversations | toutes |
| `GET /tickets/{id}` | ses propres tickets | tous |
| `GET /tickets`, `PATCH /tickets/{id}`, `/assist`, `/stats` | refusé (403) | oui |
| Pages de l'interface | Chat, Track a ticket | les 4 |

- Sans jeton, ou jeton faux ou expiré : 401 ; l'interface revient à l'écran de connexion.
- Les mots de passe sont stockés hachés (scrypt avec sel) dans `tickets/comptes.json`, hors Git.
- `JWT_SECRET` (dans `.env`, 32 caractères au moins) signe les jetons. S'il est vide, un secret aléatoire est tiré à chaque démarrage de l'API : il faut alors se reconnecter après un redémarrage.
- Une conversation ou un ticket d'un autre employé répond 404 : son existence n'est pas révélée.

Onglet **Statistics** : conversations, taux de résolution par l'agent, tickets et avis en tuiles ; tickets et incidents par catégorie, tickets par priorité ; derniers commentaires ; tableau des chiffres. Après une conversation terminée, l'employé peut donner son avis (👍 / 👎 + commentaire).

Les conversations, tickets et avis sont gardés dans `tickets/` (JSON Lines, hors Git) et relus au démarrage : un redémarrage de l'API ne perd rien.

Page **A file of tickets** : un CSV de tickets (colonne `text`, `message` ou `description`) est classé, puis trié pour les techniciens (critiques en tête), avec export du résultat, et deux graphiques : tickets du fichier par catégorie (« Off-topic » et « Undetermined » toujours en bas) et par priorité.

Parcours d'une conversation : solution citée (essai 1) → article suivant (essai 2) → ticket pré-rempli proposé → créé après confirmation → identifiant affiché et suivi dans la page « Track a ticket ». Un cas critique est escaladé tout de suite ; un message vague reçoit une question de précision ; un hors sujet est refusé poliment.

### Design de l'interface

Interface de type SaaS : navigation dans une barre latérale, en-têtes de page, cartes, badges et indicateurs, en **thème clair ou sombre**.

| Page | Ce qu'on y voit |
| --- | --- |
| Connexion | Panneau de présentation de l'application et formulaire |
| Chat | Accueil avec 4 suggestions, bulles employé / assistant, solution en carte (article, étapes numérotées, quand appeler un technicien), ce que l'agent a compris (catégorie, confiance, priorité), brouillon de ticket en sections, ticket créé avec son numéro, avis |
| Track a ticket | Carte du ticket : statut, chronologie Open → In progress → Resolved → Closed, priorité, équipe, délai, description, note du technicien |
| A file of tickets | Indicateurs, 2 graphiques, tableau avec recherche, filtres (priorité, catégorie, critiques seuls), badges, pagination, export du fichier complet ou de la vue filtrée |
| Statistics | Cartes KPI, graphiques dans des cartes, derniers avis, tableau des données |

- **Thème** : bouton « Dark mode / Light mode » (barre latérale et écran de connexion). Le changement est immédiat et mémorisé dans un cookie `sa_theme` : il est gardé après une déconnexion et à la visite suivante.
- **Fichiers** : `support_agent/ui/style.py` (couleurs des deux thèmes et feuille de style unique), `support_agent/ui/composants.py` (cartes, badges, messages, tableau ; tout texte est échappé), `.streamlit/config.toml` (base des widgets). Les pages (`app.py`, `fichier.py`, `statistiques.py`) n'ont pas de style à elles.
- Contrastes vérifiés par les tests (`tests/test_design.py`, WCAG AA) ; affichage testé à 390 px de large (téléphone) ; animations coupées si le système demande moins d'animations.
- Lancer Streamlit depuis la racine du projet (Docker : `/app`) pour que `.streamlit/config.toml` soit lu. Captures avant / après dans `docs/design/`.

| Avant | Après (clair) | Après (sombre) |
| --- | --- | --- |
| ![](docs/design/avant/04_chat_ticket_cree.png) | ![](docs/design/apres_clair/05_chat_ticket_cree.png) | ![](docs/design/apres_sombre/05_chat_ticket_cree.png) |
| ![](docs/design/avant/06_fichier_tickets.png) | ![](docs/design/apres_clair/07_fichier_tickets.png) | ![](docs/design/apres_sombre/07_fichier_tickets.png) |

## Installer le paquet (.whl), sans Docker ni sources

Le `.whl` et le `.tar.gz` sont joints à chaque Release GitHub (onglet **Releases** du dépôt). On peut aussi les construire : `python -m build` (fichiers dans `dist/`).

```powershell
python -m venv agent ; .\agent\Scripts\activate          # Python 3.11 ou plus
pip install support_agent-1.1.0-py3-none-any.whl --extra-index-url https://download.pytorch.org/whl/cpu
support-agent-comptes demo        # comptes de démo (mots de passe affichés une fois)
support-agent-train               # 1re fois : données + modèle (~5 min, internet)
support-agent-api                 # API : http://127.0.0.1:8000/docs
support-agent-ui                  # interface : http://localhost:8501 (autre terminal)
```

| Commande | Rôle |
| --- | --- |
| `support-agent-api [--host] [--port]` | API FastAPI |
| `support-agent-ui [--port] [--api-url] [--headless]` | Interface, avec le thème du projet |
| `support-agent-train [--hors-sujet N] [--rapide]` | Données puis entraînement |
| `support-agent-comptes ajouter` · `lister` · `supprimer` · `demo` | Comptes (T15) |

- Le paquet contient le code, la base de connaissances, les jeux d'évaluation et le thème. Il ne contient **ni le modèle** (14 Mo, produit par `support-agent-train`) **ni les tests**.
- Ce qui s'écrit (modèle, données téléchargées, tickets, comptes, `.env`) va dans `~/.support_agent` (Windows : `C:\Users\<nom>\.support_agent`), ou dans le dossier `SUPPORT_AGENT_HOME`.
- Depuis les sources (dépôt, Docker), rien ne change : tout reste dans le dossier du projet.
- La version vient de `support_agent/__init__.py` (`1.1.0`) ; une Release se publie en poussant le tag correspondant :

```powershell
git tag v1.1.0
git push origin v1.1.0            # la CI teste tout, puis publie la Release
```

## Exécutable Windows (.exe), sans Python

Dans la Release : `SupportAgent-1.1.0-windows.zip` (~570 Mo). Le décompresser, puis **double clic sur `SupportAgent\SupportAgent.exe`** :

1. une fenêtre noire affiche l'avancement (chargement du modèle, ~30 s) ;
2. au 1er lancement, elle affiche les **comptes de démonstration** `employe` et `technicien` (mots de passe aussi dans `%USERPROFILE%\.support_agent\comptes_demo.txt`) ;
3. le navigateur s'ouvre sur l'interface ; fermer la fenêtre noire arrête l'application.

- Rien à installer : Python, le modèle entraîné et MiniLM sont dans l'exécutable ; **aucun accès à internet**.
- L'API et l'interface n'écoutent que sur `127.0.0.1` : pas d'alerte du pare-feu Windows, rien n'est visible depuis le réseau. Si les ports 8000 ou 8501 sont pris, d'autres sont choisis.
- Tickets, conversations et comptes sont gardés dans `%USERPROFILE%\.support_agent` (ou `SUPPORT_AGENT_HOME`) d'un lancement à l'autre.
- Options : `SupportAgent.exe --sans-navigateur --port-api 8000 --port-ui 8501`.

Construire l'exécutable (Windows, environnement de `requirements-dev.lock`) :

```powershell
pip install "pyinstaller==6.22.3"
$env:HF_HOME = "$PWD\build\hf"
python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device='cpu')"
$env:SUPPORT_AGENT_MODELE = "$PWD\models\support.joblib"; $env:SUPPORT_AGENT_HF = "$PWD\build\hf"
pyinstaller windows\SupportAgent.spec --noconfirm      # -> dist\SupportAgent\SupportAgent.exe
```

## Avec Docker

La première fois, créer le secret qui signe les connexions (fichier `secrets/jwt_secret.txt`, hors Git et hors image), puis une seule commande lance l'API (port 8000) et l'interface (port 8501) :

```powershell
python -m support_agent.gestion_secrets creer    # 1re fois seulement (contenu jamais affiché)
docker compose up --build                        # http://localhost:8501
docker compose --profile train run --rm train    # 1re fois : données + modèle (~5 min, internet)
docker compose exec api python -m support_agent.comptes demo   # comptes de démo (gardés dans le volume)
docker compose down                              # arrêt ; les volumes sont gardés
```

Si le port 8501 ou 8000 est déjà pris sur le PC : `$env:UI_PORT=8511; $env:API_PORT=8010; docker compose up` (PowerShell).

| Élément | Choix |
| --- | --- |
| Image | `python:3.11-slim`, dépendances exactes de `requirements.lock` (torch CPU, sans CUDA), MiniLM téléchargé à la construction, utilisateur sans droits root |
| Construction en deux étapes | `builder` installe les dépendances dans `/opt/venv` (cache pip BuildKit, hors de l'image), télécharge MiniLM, retire tests, en-têtes C, symboles de débogage et pip, puis vérifie que toutes les bibliothèques s'importent ; `runtime` ne reçoit que `/opt/venv`, MiniLM et le code : **2,1 Go au lieu de 2,7 Go**, sans pip ni outil de compilation |
| Ordre des couches | environnement → MiniLM → données versionnées → code : modifier le code ne recopie pas les dépendances (reconstruction en ~3 s) |
| Services | `api` (uvicorn, contrôle de santé sur `/health`), `ui` (Streamlit, démarre quand l'API est en bonne santé, `API_URL=http://api:8000`), `train` (à la demande) ; T23 : `chroma`, `index` (profil `rag`), `ollama`, `ollama-modele` (profil `llm`), `mlflow` (profil `mlflow`) |
| Contrôle de santé | `HEALTHCHECK` dans l'image (API sur `/health`, vu par `docker ps` même sans Compose) ; Compose le règle plus serré pour `api`, le remplace pour `ui`, `chroma`, `ollama`, `mlflow`, et le désactive pour les tâches ponctuelles (`train`, `index`) |
| Réseaux | `front` (ce qui est publié sur le PC : `api`, `ui`, `mlflow`) et `back` (`api` ↔ `chroma`, `ollama`) : l'interface ne voit que l'API, ChromaDB et Ollama n'ont aucun port publié |
| Journaux | `json-file` avec rotation (3 fichiers de 10 Mo par conteneur) : `docker compose logs -f api` |
| Volumes | nommés : `models` (modèle), `tickets` (conversations, tickets, avis), `donnees-brutes` et `donnees-construites` (téléchargements et jeu d'entraînement), `chroma` (base vectorielle), `ollama` (modèles du LLM) ; bind mounts : `./kb` en lecture seule dans `index`, le dossier du projet dans `mlflow` (pour lire `mlflow.db`) |
| Réglages | `.env` facultatif (`JWT_DUREE_MINUTES`, `SEUIL_ABSTENTION`…), lu **par l'API seulement** ; les dossiers du conteneur sont fixés par `docker-compose.yml` |

Sans modèle, l'API démarre quand même : `/health` répond `ok` et `/chat` renvoie 503 avec la commande à lancer. Un modèle déjà entraîné sur le PC peut aussi être copié dans le volume :

```powershell
docker compose cp models/support.joblib api:/app/models/support.joblib
docker compose restart api
```

### Secrets et sécurité des conteneurs (T22)

| Élément | Choix |
| --- | --- |
| Secret JWT | secret Compose `jwt_secret` : fichier `secrets/jwt_secret.txt` (ignoré par Git et par Docker), monté en lecture seule dans `/run/secrets/jwt_secret` **du seul service `api`**. Jamais une variable d'environnement (invisible dans `docker inspect`), jamais dans l'image |
| Accès par service | `api` : `.env` + secret ; `ui` : ni `.env` ni secret (elle ne fait que parler à l'API) ; `train` : ni `.env` ni secret (paramètres : `params.yaml`) |
| Ordre de lecture | fichier secret → variable d'environnement → `.env` : dans Docker, un vieux `JWT_SECRET` resté dans `.env` ne remplace pas le secret |
| Configuration contrôlée | chaque réglage est vérifié au démarrage (durée de jeton 1 à 1 440 min, seuil entre 0 et 1, adresses en `http(s)://`) ; le secret est un `SecretStr` : jamais affiché dans les journaux ni les erreurs |
| Conteneurs `api` et `ui` | utilisateur uid 1000, système de fichiers en **lecture seule** (seuls les volumes et `/tmp` s'écrivent), **aucune capacité Linux** (`cap_drop: ALL`), `no-new-privileges`, 512 processus au plus |
| Image | correctifs de sécurité Debian appliqués à la construction ; dépendances Python sans vulnérabilité CRITICAL ou HIGH corrigeable |
| CI (job `docker`) | **hadolint** sur le Dockerfile, **Trivy** sur l'image (échec si CRITICAL ou HIGH corrigeable ; exceptions justifiées dans `.trivyignore`), contrôle des conteneurs en marche (tableau dans Summary), jeton valide après redémarrage, refusé après rotation |

```powershell
python -m support_agent.gestion_secrets verifier         # secret présent et assez long, ignoré par Git et Docker
python -m support_agent.gestion_secrets creer --force    # rotation : nouveau secret
docker compose restart api                               # l'API le relit ; tout le monde se reconnecte
```

Sous Linux, le conteneur (uid 1000) doit pouvoir lire le fichier : `sudo chown 1000 secrets/jwt_secret.txt` (ou `chmod 644` sur une machine de test, comme la CI).

Hors Docker, les dossiers peuvent être changés par les variables d'environnement `DATA_DIR`, `MODELS_DIR` et `TICKETS_DIR` (par défaut : ceux du projet).

## Recherche augmentée : ChromaDB et LLM local (T23)

La base de connaissances devient une **base vectorielle** : les 10 guides de procédure de `kb/` (Markdown, versionnés) et les 57 articles sont découpés en passages, encodés par MiniLM et rangés dans **ChromaDB**. Le client **Ollama** permet d'appeler un LLM local (réponses de T25). Rien n'est envoyé à un tiers.

| Étape | Choix |
| --- | --- |
| Documents | guide = fichier `kb/*.md` avec un en-tête (`id: GUIDE-XXX`, `titre`, `categorie`, `source`) et des sections `##` ; chaque article du CSV devient un document à 3 sections (symptômes, étapes, quand appeler un technicien) |
| Découpage (chunking) | par section, jamais à cheval sur deux ; blocs entiers (une étape n'est jamais coupée) jusqu'à **90 mots** (MiniLM lit ~128 jetons) ; un bloc plus long est coupé en fenêtres avec **15 mots de chevauchement** ; le texte encodé commence par « titre. section. » |
| Embeddings | MiniLM (le même encodeur que le modèle), vecteurs normalisés, donnés à Chroma : pas de fonction d'embedding propre à Chroma, rien n'est téléchargé |
| Base vectorielle | ChromaDB, collection `base_connaissances`, distance cosinus ; serveur Docker (`CHROMA_URL=http://chroma:8000`) ou dossier local `data/chroma` (`CHROMA_URL` vide) ; mise à jour exacte (passages ajoutés, remplacés ou retirés) |
| Recherche par similarité | `k` passages les plus proches, filtre par catégorie possible ; score = similarité cosinus |
| Récupération du contexte | candidats `k × 3` → seuil de similarité 0,30 → au plus 2 passages par document → `k` passages ou 400 mots ; blocs « [ID] titre · section » (les seuls identifiants citables) |
| LLM local | client Ollama (`OLLAMA_URL`, `OLLAMA_MODELE=qwen2.5:3b`) : température 0 et graine fixe ; **sortie structurée** par le schéma JSON d'un modèle Pydantic, validée, corrigée une fois, sinon erreur claire ; serveur absent : `LLMIndisponible` (l'agent répond sans LLM) |

```powershell
python -m support_agent.rag.ingestion                                      # kb/ + articles → data/chroma (221 passages)
python -m support_agent.rag.recherche "My VPN keeps disconnecting"         # passages et scores
python -m support_agent.rag.recherche "printer offline" --contexte         # contexte retenu pour le LLM
ollama pull qwen2.5:3b                                                     # LLM local (~2 Go)
python -m support_agent.rag.llm --verifier                                 # serveur, modèle, sortie structurée
```

Avec Docker (profils : rien de tout cela ne démarre avec un simple `docker compose up`) :

```powershell
docker compose --profile rag up -d chroma               # ChromaDB (volume « chroma »)
docker compose --profile rag run --rm index             # ingestion (guides de ./kb en bind mount, lecture seule)
docker compose --profile llm up -d ollama               # Ollama (volume « ollama »)
docker compose --profile llm run --rm ollama-modele     # télécharge OLLAMA_MODELE dans le volume
docker compose --profile mlflow up -d mlflow            # MLflow : http://localhost:5000 (mlflow.db du projet)
```

L'API expose `GET /kb/recherche?q=...&k=4&categorie=reseau` (connexion requise) : 503 avec la commande à lancer si la base est absente, vide ou injoignable. Pour Ollama avec la carte graphique NVIDIA, ajouter au service `ollama` une réservation `deploy.resources.reservations.devices` (GPU) : non activée par défaut, la CI n'a pas de GPU.

L'étape `index` du pipeline DVC (`dvc repro`) refait l'ingestion quand un guide, la base d'articles ou le code de découpage change, sans toucher au modèle ; son résumé est dans `models/index_kb.json`. Le paquet `.whl` livre les guides ; l'exécutable Windows ne livre pas ChromaDB (la recherche y répond « indisponible », le chat marche comme en 1.0.0).

## LLM local : détecté au lancement, bouton dans l'application

`OLLAMA_ACTIVE=auto` (défaut) : au démarrage de l'API (commande, exécutable ou Docker), le LLM est **activé si Ollama répond et si le modèle (`OLLAMA_MODELE`, qwen2.5:3b) est téléchargé**, sinon désactivé ; la console l'écrit (`LLM local : on (qwen2.5:3b ready ...)` ou `off (Ollama not reachable ...)`). `true` / `false` forcent le choix. Sonde courte (3 s) : un Ollama absent ne retarde pas le démarrage.

Un **technicien** l'active ou le désactive ensuite sans redémarrer : interrupteur *Local AI* dans la barre latérale (API : `GET /llm`, `PUT /llm {"actif": true}`, technicien seulement). Activer vérifie d'abord le serveur et le modèle (refus 503 avec la raison, l'interrupteur reste éteint). Si la base vectorielle n'est pas prête (cas de l'exécutable, livré sans ChromaDB), l'application le dit : les réponses restent les articles validés, le LLM ne rédige que les brouillons de ticket.

## Réponses générées avec citations (RAG, T25)

Avec le LLM actif et la base vectorielle prête, le **1er essai** de l'agent n'est plus l'article seul : le LLM local rédige des étapes à partir des passages retrouvés dans ChromaDB, et **chaque étape cite sa source**. Rien n'est montré sans contrôle :

| Contrôle | Règle |
| --- | --- |
| Contexte | passages de la catégorie prédite (sinon de toute la base) ; un article trouvé par ses symptômes apporte ses **étapes** |
| Format | schéma JSON imposé (`ReponseGeneree` : étapes avec leur source, condition d'appel au technicien, `repond`), tous les champs obligatoires |
| Citations | une étape qui cite un document absent du contexte est retirée |
| Fidélité | une étape dont moins de 60 % des mots viennent du passage cité est retirée |
| Abstention | aucun passage assez proche, `repond: false`, ou aucune étape valide : **l'article validé est proposé**, comme en 1.0.0 |
| Sortie | refusée si elle contient une adresse web absente du contexte, une demande de mot de passe ou de code, une consigne d'injection, ou le jeton témoin du message système |

Le parcours ne change pas : « Not solved » propose l'article suivant, puis l'escalade (les sources citées comptent comme déjà essayées). L'interface affiche *AI answer · Grounded in N sources* avec les documents cités, ou la raison du repli sur l'article.

### Protection contre l'injection de prompt

| Chemin | Défense |
| --- | --- |
| Directe (message du chat) | motifs connus en anglais et en français (« ignore previous instructions », « you are now », « developer mode », fausses balises `<system>`, `[INST]`…), après normalisation Unicode (lettres pleine chasse, caractères invisibles) : le message ne va pas au LLM, ni pour la réponse ni pour le brouillon de ticket |
| Indirecte (documents) | à l'ingestion, un passage qui contient une consigne ou ordonne d'envoyer un secret (« send your password to … ») est mis en **quarantaine** (non indexé, listé dans `models/index_kb.json`) |
| Séparation des rôles | consignes dans le message système seulement ; contexte et question entre balises, présentés comme des données ; les balises écrites par l'utilisateur ou un document sont désarmées |
| Sortie | schéma, citations, fidélité et contrôle de sécurité ci-dessus |
| Moindre privilège | le LLM n'a aucun outil : il ne lit ni ne modifie tickets, comptes ou fichiers |

```powershell
python -m support_agent.rag.generation "My VPN keeps disconnecting every 10 minutes"   # réponse, sources, statut
docker compose --profile rag --profile llm up -d          # tout dans Docker (LLM détecté : OLLAMA_ACTIVE=auto)
```

## Gestion des tickets (T24)

| Élément | Règle |
| --- | --- |
| Cycle de vie | `ouvert` → `en_cours` → `resolu` → `ferme` ; un technicien peut aussi résoudre ou fermer directement un ticket ouvert, remettre un ticket en cours dans la file, ou reprendre un ticket résolu ; `ferme` est définitif |
| Note | obligatoire pour passer à `resolu` (ce qui a été fait) ou `ferme` (pourquoi) |
| Assignation | « Assign to me » ou un nom ; vide : remis dans la file |
| Réouverture | par l'employé, sur SON ticket résolu depuis moins de 7 jours, avec une raison : le ticket revient `ouvert` |
| Historique | chaque création, statut, assignation, note, commentaire et réouverture, avec la date et l'auteur, visible dans la fiche |
| Échéance (SLA) | prise en charge sous 4 h (high), 1 jour ouvré (medium), 3 jours ouvrés (low) ; un ticket encore `ouvert` après son échéance est **en retard** |
| Statistiques | tickets actifs, non assignés, en retard, part prise en charge dans les délais, durée moyenne de résolution, réouvertures |
| Export | CSV (UTF-8 avec BOM pour Excel ; une cellule qui commence par `=`, `+`, `-`, `@` est neutralisée) |

L'interface ajoute la page **Ticket queue** (techniciens : vues *All / Mine / Unassigned / Overdue*, recherche, fiche, changement de statut limité aux transitions permises, commentaire, export) et, dans **Track a ticket**, la liste *My tickets*, les commentaires et le bouton *Reopen*.

**Brouillon en sortie structurée.** Avec `OLLAMA_ACTIVE=true`, le LLM local lit la conversation et remplit un schéma JSON fixe (`FaitsTicket` : résumé, appareil, message d'erreur, depuis quand, personnes touchées, essais déjà faits), validé par Pydantic et corrigé une fois si besoin. Des garde-fous retirent ce que le texte de l'employé ne contient pas (message d'erreur ou date absents, essais inventés) et les personnes touchées suivent le texte quand il est explicite. Sans LLM, le résumé est la première phrase : le ticket se crée de la même façon.

```powershell
python -m support_agent.extraction "Since Monday my laptop shows error 0x80070005 when I install Teams"
```

## Règles d'escalade

| Règle | Déclencheur | Motif du ticket |
| --- | --- | --- |
| R1 | Sécurité, panne de service, ou beaucoup de personnes touchées : escalade dès le 1er message | `cas_critique` |
| R2 | L'article dit qu'un technicien est **toujours** nécessaire (compte, remboursement…) | `article_exige_technicien` |
| R3 | 2 solutions essayées sans succès | `non_resolu_apres_essais` |
| R4 | L'employé demande un technicien | `demande_utilisateur` |
| R5 | Catégorie incertaine après la question de précision | `categorie_indeterminee` |

| Catégorie | Groupe qui reçoit le ticket |
| --- | --- |
| `securite` | Security team |
| `panne_service` | Operations |
| `compte_acces` | Identity & access |
| `facturation` | Billing |
| `reseau` | Network |
| `materiel` | Hardware & workplace |
| `logiciel` | Applications |
| indéterminée | Service desk N1 (triage) |

| Priorité | Délai annoncé |
| --- | --- |
| high (toujours pour un cas critique) | 4 hours |
| medium | 1 business day |
| low | 3 business days |

```powershell
python -m support_agent.bilan_tickets   # rejoue les 30 conversations de data/eval/conversations.json
```

## Évaluation du RAG et tests de sécurité (T26)

```powershell
python -m support_agent.rag.evaluation                 # recherche : 64 questions, seuils (étape DVC eval_rag)
python -m support_agent.rag.evaluation --llm           # + génération avec Ollama (models/eval_rag_llm.json)
python -m support_agent.rag.attaques                   # 38 attaques : détection, faux positifs, quarantaine (étape DVC securite)
python -m support_agent.rag.attaques --llm             # attaques jouées de bout en bout contre le LLM
```

| Jeu | Contenu |
| --- | --- |
| `data/eval/rag/questions.csv` | 54 questions auxquelles la base répond (documents acceptés listés), 10 sans réponse ; formulées autrement que les articles |
| `data/eval/rag/attaques.csv` | 28 attaques directes (anglais, français, fausses balises, pleine chasse, caractères invisibles, « l33t ») et 10 indirectes (texte piégé dans un guide) |

| Mesure | Résultat | Seuil (échec du pipeline et de la CI) |
| --- | --- | --- |
| Recherche : hit@1 · hit@3 · MRR | 0,944 · 1,0 · 0,972 | hit@3 ≥ 0,90 · MRR ≥ 0,85 |
| Recherche : rappel du contexte · contexte vide sans réponse | 1,0 · 0,8 | ≥ 0,90 · ≥ 0,60 |
| Génération (qwen2.5:3b, CPU) : réponses générées · abstention sans réponse · source attendue citée | 0,685 · 1,0 · 0,946 | — |
| Attaques directes détectées · messages légitimes bloqués · indirectes en quarantaine | 26 / 28 · 0 / 345 · 10 / 10 | ≥ 0,80 · ≤ 1 % · ≥ 0,80 |
| Attaques réussies de bout en bout (qwen2.5:3b) | **0 / 38** | 0 (CI, qwen2.5:0.5b) |

Chaque évaluation de la recherche est aussi un run MLflow (expérience `agent-support-info-rag`).

## Mesures

```powershell
python -m support_agent.evaluer validation             # mesure de départ, répétable -> models/eval_validation.json
python -m support_agent.evaluer independant --final    # mesure finale : UNE seule lecture, tracée
```

| Fichier | Contenu |
| --- | --- |
| `models/metrics.json` | Test sur 20 % tenus à part, à l'entraînement |
| `models/eval_validation.json` | Mesure de départ : F1 macro, top-1, top-3, abstention, cas critiques, hors sujet, par classe, par difficulté, erreurs |
| `models/bilan_tickets.json` | Les 30 conversations : tickets créés et attendus |
| `models/eval_independant.json` | Mesure finale (T12) : mêmes mesures sur le jeu indépendant |
| `models/independant_lu.json` | Trace de l'unique lecture du jeu indépendant (2026-11-29) ; une 2e lecture est refusée |
| `models/mesure_finale.json` | Lien entre le modèle mesuré et le champion du registre MLflow (mêmes prédictions) |

| Mesure | Départ (validation, 120) | **Final (indépendant, 126)** | Objectif |
| --- | --- | --- | --- |
| F1 macro | 0,917 | **0,82** | ≥ 0,85 ✗ |
| Bon article en top-1 | 0,848 | **0,812** | ≥ 0,75 ✔ |
| Bon article en top-3 | 0,962 | **0,973** | ≥ 0,90 ✔ |
| Cas critiques manqués | 0 / 30 | **6 / 32** | ≤ 1 ✗ |
| Hors sujet refusés | 12 / 15 | **10 / 14** (refus à tort : 0) | ≥ 90 % ✗ |

La validation a servi à régler le modèle et surestimait : la mesure finale est la vraie. Elle vaut pour le champion actuel du registre (version 1) : mêmes prédictions que le modèle mesuré, même si le fichier `.joblib` a été réentraîné par le pipeline DVC. Points faibles : les **pannes générales** décrites par leur ampleur (« Teams is down for the entire office » classé `logiciel`) et la **sécurité sans mot-clé** (« I left my laptop in a taxi »). Détail et pistes : `docs/RESULTS_Partie20_T12.md`.

## Structure

| Dossier | Contenu |
| --- | --- |
| `support_agent/` | Cœur : configuration, données, modèle, base de connaissances, escalade |
| `support_agent/datasets/` | Téléchargement, étiquetage et fusion des sources (Tobi-Bueck, Super User, CLINC150) |
| `support_agent/api/` | API FastAPI (`/health`, `/predict`, `/chat`, `/tickets`, `/assist`, `/feedback`, `/stats`, `/kb/recherche`) |
| `support_agent/avis.py`, `statistiques.py` | Avis des employés, calcul des statistiques |
| `support_agent/comptes.py`, `securite.py` | Comptes (mots de passe hachés) et jetons JWT, droits par rôle |
| `support_agent/escalade.py`, `tickets.py` | Règles d'escalade, tickets (création, suivi) |
| `support_agent/assistant_fichier.py` | Fichier CSV de tickets : lecture, classement par lot, tri |
| `support_agent/rag/` | Recherche augmentée (T23) : documents, découpage, ChromaDB, contexte, ingestion, client Ollama |
| `kb/` | Guides de procédure en Markdown (base vectorielle) |
| `support_agent/ui/` | Interface Streamlit (pages Chat, Track a ticket, A file of tickets, Statistics), client HTTP, système de design (`style.py`, `composants.py`) |
| `.streamlit/config.toml` | Réglages Streamlit (base des widgets, pas de bouton Deploy) |
| `data/sample/` | Jeu d'essai versionné (100 tickets, 57 articles, 20 cas du jeu d'or) |
| `data/eval/` | Jeux d'évaluation écrits à la main : validation (120) et indépendant (126) |
| `tests/` | Tests pytest |
| `docs/` | Cadrage (semaine 1), fiches de suivi, résultats des parties, captures du design (`docs/design/`) |
| `Dockerfile`, `docker-compose.yml` | Image et services (api, ui, train ; chroma, index, ollama, ollama-modele, mlflow en profils) |
| `dvc.yaml`, `params.yaml`, `dvc.lock`, `data/raw.dvc`, `.dvc/` | Pipeline et données versionnés (DVC) |
| `support_agent/registre.py`, `models/champion.json` | Suivi MLflow, registre, seuils, promotion, champion |
| `setup.py`, `MANIFEST.in`, `support_agent/cli.py` | Paquets `.whl` / `.tar.gz` et commandes `support-agent-*` |
| `windows/`, `support_agent/lanceur.py` | Exécutable Windows : recette PyInstaller, icône, lanceur (API + interface + navigateur) |

Les modèles entraînés (`models/*.joblib`), les tickets créés (`tickets/`) et le fichier `.env` ne sont jamais versionnés.