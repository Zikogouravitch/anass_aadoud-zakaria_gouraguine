# Résultats — Partie 23 (T17 bis : correctif de l'exécutable Windows, fiches de suivi)

## Problème constaté sur la Release `v1.0.0`

`SupportAgent-1.0.0-windows.zip` : l'API démarre et le modèle se charge, mais la page de l'interface affiche :

```
ImportError: cannot import name 'composants' from 'support_agent.ui' (unknown location)
```

| Contrôle | Résultat |
| --- | --- |
| Modules `support_agent.*` présents dans l'exe 1.0.0 | 29, dont **aucun** `support_agent.ui.*` (seul `app.py` était copié comme fichier de données) |
| Cause | `collect_submodules("support_agent")` importe le paquet ; le job `exe` de la CI ne l'installe pas (`pip install -r requirements-dev.lock` seulement), donc la liste était vide. Seuls les modules importés par le lanceur entraient dans l'exe ; l'interface, importée seulement par `app.py`, manquait |
| Pourquoi la CI était verte | elle vérifiait `/_stcore/health` (serveur Streamlit), qui répond sans exécuter `app.py` |

## Correctif

| Fichier | Changement |
| --- | --- |
| `windows/SupportAgent.spec` | la liste des modules vient des fichiers `support_agent/**/*.py` (aucun import nécessaire) ; seul `support_agent.registre` (registre MLflow, outil de la CI) reste dehors ; **la construction s'arrête** si un module du projet n'est pas dans l'exe |
| `tests/test_lanceur.py` | nouveau test : la recette n'utilise plus `collect_submodules` sur le paquet, contient la vérification, et sa liste comprend tous les modules (dont les 6 de `support_agent.ui`) |

## Exécutable reconstruit et vérifié

Construit avec PyInstaller 6.22.3 dans un environnement installé depuis `requirements-dev.lock` **sans installer le projet** (comme la CI), avec le modèle de la Release 1.0.0.

| Contrôle | Résultat |
| --- | --- |
| Construction | « exe : 43 modules du projet inclus », aucun manquant |
| Modules `support_agent.ui.*` dans l'exe | `app`, `client`, `composants`, `fichier`, `statistiques`, `style` |
| Lancement sans Python (PATH réduit à Windows) | `/health` : `{"status":"ok","modele_charge":true,"version":"1.0.0"}` ; interface `ok` |
| Interface dans un navigateur | page de connexion affichée ; connexion `employe` ; « My VPN keeps disconnecting every 10 minutes » → **KB-NET-01** (Network · 95 % · Medium) |
| Archive | `SupportAgent-1.0.0-windows.zip` : 562 Mo, 7 475 fichiers, intègre |

## Tests et qualité du code

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **384 passed** · couverture **99,70 %** |
| `ruff check .` | All checks passed |
| `mypy support_agent tests setup.py windows/SupportAgent.py` | Success: no issues found in 74 source files |

Le modèle, l'API, l'interface, Docker et les mesures ne changent pas.

## Fiches de suivi ajoutées (`docs/suivi/`)

| Fiche | Période | Contenu |
| --- | --- | --- |
| Semaine 2 : version minimale mesurée | 17 au 22/11/2026 | engagements de la semaine 1 relus, parcours minimal, mesure de départ (F1 0,917 sur la validation), écarts, contributions (T1 à T7, tag `s2`) |
| Semaine 3 : version déployée | 23 au 29/11/2026 | F3, Docker, CI, JWT, paquets, exécutable (T8 à T11, T14 à T18, `v0.14.0`, `v0.15.0`), mesure finale lue le 29/11 |
| Semaine 4 : MLOps, mesure finale et livraison | 30/11 au 06/12/2026 | DVC, MLflow, multi-étapes, secrets (T19 à T22), mesure finale reliée au champion (F1 0,82, 6 / 32 critiques), compte rendu, `v1.0.0`, correctif de l'exécutable |

Chaque fiche relit les engagements de la précédente avec le lien des commits, et signale ses écarts et blocages.