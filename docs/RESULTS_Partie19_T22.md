# Résultats — Partie 19 (T22 : secrets, configuration et sécurité des conteneurs)

## Tests et qualité du code

Python 3.11, environnement neuf installé depuis le nouveau `requirements-dev.lock`, dans un clone Git neuf, sans données DVC (comme la CI).

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | 369 réussis · couverture 99,70 % (`config.py` 100 %, `gestion_secrets.py` 98 %) |
| Nouveaux tests | `test_secrets.py` (23) ; `test_docker.py` (+3 : secret et `.env` seulement dans l'API, conteneurs durcis, secrets hors Git et hors image) ; `test_ci.py` (+1) |
| `ruff` · `mypy` | aucun problème (69 fichiers) |
| `actionlint` · `docker compose config` · **hadolint** | aucun problème |

## Secrets : qui reçoit quoi

| Service | `.env` (réglages) | Secret `jwt_secret` (`/run/secrets/jwt_secret`) |
| --- | --- | --- |
| `api` | oui | oui (lecture seule) |
| `ui` | non | non |
| `train` | non | non |

Le secret vient de `secrets/jwt_secret.txt` (créé par `python -m support_agent.gestion_secrets creer`, 64 caractères aléatoires, droits 600, contenu jamais affiché), ignoré par Git et par Docker. Ordre de lecture : fichier secret → variable d'environnement → `.env`.

## Conteneurs en marche (Docker Desktop, projet séparé `ci-local`)

| Contrôle | api | ui |
| --- | --- | --- |
| Utilisateur (uid) | 1000 | 1000 |
| Système de fichiers en lecture seule | true | true |
| Écriture dans /app | refusée | refusée |
| Capacités retirées | ALL | ALL |
| Options de sécurité | no-new-privileges:true | no-new-privileges:true |
| Secret /run/secrets/jwt_secret | présent | absent |
| JWT_SECRET dans l'environnement | 0 | 0 |
| Erreurs « lecture seule » dans les journaux | 0 | 0 |

| Scénario | Résultat |
| --- | --- |
| Jeton obtenu **avant** un redémarrage de l'API, utilisé après | accepté : `solution_proposee` · `reseau` · KB-NET-01 (avant T22, sans secret : jeton perdu à chaque redémarrage) |
| Message critique « I clicked a phishing link… » | `escalade_proposee` · `securite` · critique |
| Rotation (`creer --force` + redémarrage), ancien jeton | **401** ; nouvelle connexion : 200 |
| Copie du modèle dans le volume (`docker compose cp`) malgré la lecture seule | OK |
| Interface Streamlit | `/_stcore/health` ok, page 200 |

## Configuration contrôlée

| Réglage invalide | Avant | Après |
| --- | --- | --- |
| `JWT_DUREE_MINUTES=0` ou `2000` | accepté | refusé au démarrage (1 à 1 440) |
| `SEUIL_ABSTENTION=1.5` | accepté | refusé (0 à 1) |
| `API_URL=api:8000` | accepté, erreur plus tard | refusé (`http://` ou `https://`) |
| `repr(Settings())` | secret en clair | `SecretStr('**********')` |
| `JWT_SECRET` resté dans `.env` dans Docker | utilisé | ignoré, le secret Compose passe avant (avertissement de `gestion_secrets verifier`) |

## Image : validation (hadolint, Trivy)

hadolint a signalé 5 points dans le Dockerfile de la partie 18 ; tous corrigés :

| Règle | Correction |
| --- | --- |
| DL3006 (×2) | `FROM python:3.11-slim-bookworm` écrit dans les deux étapes (plus d'`ARG`) |
| DL3045 | `WORKDIR /build` dans l'étape builder |
| SC2015 | `useradd … && … \|\| true` pouvait masquer un échec : plus aucune erreur masquée |
| DL3008 | ignoré avec justification : `binutils` n'existe que dans l'étape builder |

Trivy (CRITICAL et HIGH ayant un correctif) :

| Paquet | Avant | Après |
| --- | --- | --- |
| pillow | 12.2.0 : 10 CRITICAL, 68 HIGH | 13.0.0 |
| anyio | 4.13.0 : 1 CRITICAL | 4.14.2 |
| sentence-transformers | 5.5.1 : 1 CRITICAL | 5.7.0 (reste en 5.x) |
| urllib3 | 2.7.0 : 2 HIGH | 2.8.0 |
| filelock | 3.29.4 : 1 HIGH | 4.3.3 |
| fsspec | 2026.4.0 : 1 HIGH | 2026.9.0 |
| Debian : libpam (×4), zlib1g, libzstd1 | 6 HIGH (image de base en retard) | corrigés par `apt-get upgrade` à la construction |
| **Total** | **12 paquets, 11 CRITICAL** | **0** (étape CI : « Aucune ») |

Taille de l'image : 534 Mo compressés (532 Mo en partie 18).

## Le modèle ne change pas avec les nouvelles versions

Job `modele` de la CI rejoué dans un clone neuf avec le nouveau lock (`dvc repro` complet, 5 étapes) :

| | |
| --- | --- |
| Décision du registre | **champion** : mêmes prédictions que le champion de `champion.json` (version 1) : modèle reproduit |
| F1 validation · top-1 · top-3 | 0.917 · 0.848 · 0.962 |
| Empreinte des prédictions | `f434e94a99c2` (identique) |
| `dvc status` | Data and pipelines are up to date |

## CI (job `docker`)

Nouvelles étapes : hadolint avant la construction ; Trivy après (tableau dans Summary, échec si CRITICAL ou HIGH corrigeable ; exceptions justifiées dans `.trivyignore`, vide) ; secret créé pour le run puis `gestion_secrets verifier` ; contrôle des conteneurs en marche (tableau dans Summary) ; jeton d'avant le redémarrage réutilisé ; rotation du secret (ancien jeton → 401).
