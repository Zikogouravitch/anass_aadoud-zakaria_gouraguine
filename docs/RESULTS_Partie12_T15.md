# Résultats — Partie 12 (T15 : authentification JWT)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock` (PyJWT 2.15.1 ajouté).

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **265 passed** (17 fichiers de tests) · couverture **99,60 %** (seuil 95 %) |
| `ruff check .` | All checks passed |
| `mypy support_agent tests` | Success: no issues found in 56 source files |
| `actionlint` sur `ci.yml` | aucun problème |
| `docker compose config` | valide |

## Contrôles d'accès (tests sur l'application réelle, sans utilisateur simulé)

| Cas | Résultat |
| --- | --- |
| Sans jeton : `/chat`, `/predict`, `GET /tickets/{id}`, routes technicien | 401 + en-tête `WWW-Authenticate: Bearer` |
| Jeton faux, signé avec un autre secret, `alg: none`, sans rôle, expiré | 401 (« session expirée » pour l'expiré) |
| Employé sur `GET /tickets`, `PATCH /tickets`, `/assist`, `/stats` | 403 |
| Technicien sur ces routes | 200 |
| Bob sur la conversation, le ticket ou l'avis d'Alice | 404 (l'existence n'est pas révélée) |
| Alice sur son ticket · technicien sur le ticket d'Alice | 200 · 200 |
| Mauvais mot de passe et nom inconnu | même réponse 401, même message |
| `/health` | reste ouvert |

## Comptes

| Vérification | Résultat |
| --- | --- |
| Mot de passe dans `comptes.json` | jamais en clair (empreinte scrypt avec sel) |
| Règles | nom de 3 à 32 caractères, rôle employe ou technicien, mot de passe de 10 caractères au moins, pas de doublon |
| `comptes demo` | crée `employe` et `technicien`, mots de passe aléatoires affichés une seule fois |

## Défauts trouvés par les essais réels (Docker) et corrigés

| Défaut | Cause | Correction |
| --- | --- | --- |
| La CI aurait échoué : compte `ci` refusé | nom de 2 caractères (règle : 3 au moins) | compte `ci-test` + test qui vérifie le nom utilisé par la CI |
| Compte créé par la commande pendant que l'API tourne → connexion 401 jusqu'au redémarrage | l'API ne lisait `comptes.json` qu'au démarrage | relecture du fichier quand il change ; deux processus ne s'écrasent plus (tests ajoutés) |

## Job `docker` de la CI, rejoué en local (Docker Desktop 29.4)

| Étape | Résultat |
| --- | --- |
| `/chat` sans jeton | 401 |
| Compte créé dans le conteneur, connexion **sans** redémarrer l'API | jeton reçu |
| `/chat` connecté, sans modèle | 503 |
| `/stats` en employé | 403 |
| Mot de passe en clair dans `/app/tickets/comptes.json` | 0 occurrence |
| Modèle copié, API redémarrée : ancien jeton | 401 (pas de `JWT_SECRET` : nouveau secret au démarrage) |
| Reconnexion, puis `/chat` | `solution_proposee` · `reseau` · `KB-NET-01` |

## Interface dans un vrai navigateur (Chrome)

| Étape | Résultat |
| --- | --- |
| Avant connexion | écran « Sign in », aucun onglet |
| Mauvais mot de passe | message « nom ou mot de passe incorrect » |
| Employé connecté | 2 onglets : Chat, Track a ticket |
| Employé : phishing → Create ticket | ticket INC-00001 |
| Sign out | retour à l'écran de connexion |
| Technicien connecté | 4 onglets ; Statistics avec ses 3 graphiques |
