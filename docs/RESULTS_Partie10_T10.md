# Résultats — Partie 10 (T10 : Docker)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock`.

| Outil | Résultat |
| --- | --- |
| `pytest` | **226 passed** (14 fichiers de tests) |
| Couverture | **99 %** (1 944 instructions) |
| `ruff` | All checks passed |
| `mypy` | Success: no issues found in 50 source files |
| `docker compose config` | fichier valide |

## Critère de T10 : `docker compose up` (Docker Desktop 29.4, Windows)

| Vérification | Résultat |
| --- | --- |
| Construction de l'image (1re fois) | réussie · image de 2,7 Go (torch CPU, sans CUDA) |
| Reconstruction après un changement de code | 4 s (seule la couche du code change) |
| `api` | `healthy` · `curl /health` → `{"status":"ok", ...}` |
| `ui` | `healthy` · HTTP 200 · `/_stcore/health` → `ok` |
| Utilisateur dans le conteneur | `agent` (uid 1000), pas root |
| Port 8501 déjà pris sur le PC | port réglable : `UI_PORT=8511` → interface sur 8511 |

## Au-delà du critère

| Vérification | Résultat |
| --- | --- |
| `/chat` sans modèle | 503 avec la commande à lancer ; l'API reste `healthy` |
| Modèle copié dans le volume (`docker compose cp`) | chargé en ~10 s · `/chat` → `reseau`, `KB-NET-01` |
| Interface Docker → API Docker (Chrome) | phishing → ticket **INC-00001**, Security team |
| `docker compose down` puis `up` | modèle et ticket INC-00001 toujours présents (volumes) |
| Service `train` dans le conteneur, 1re version | **échec** : `Permission denied` sur `support.joblib` copié par root |
| Service `train` après l'enregistrement atomique | réussi : 10 721 lignes, **F1 macro 0,89**, exactitude 0,892 (comme en local) ; fichier remplacé par `agent` |
| API après l'entraînement dans Docker | `modele_charge: true` · `/chat` → `reseau`, `KB-NET-01` |

## Volumes créés

| Volume | Contenu |
| --- | --- |
| `agent-support-info_models` | `support.joblib` (14 Mo), `metrics.json` |
| `agent-support-info_tickets` | conversations, tickets, avis |
| `agent-support-info_donnees-brutes` | téléchargements (Tobi-Bueck, Super User, CLINC150) |
| `agent-support-info_donnees-construites` | jeu d'entraînement et vecteurs MiniLM en cache |
