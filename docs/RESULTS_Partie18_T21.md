# Résultats — Partie 18 (T21 : Docker multi-étapes, image et couches optimisées)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock` (aucune nouvelle dépendance).

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` (clone neuf, sans données DVC, comme la CI) | 342 réussis, 1 ignoré · couverture 99,76 % |
| `test_docker.py` | 15 tests (dont 2 nouveaux : deux étapes, ordre des couches) |
| `test_ci.py` | nouveau test : étape de contrôle de l'image dans le job `docker` |
| `ruff` · `mypy` | aucun problème (67 fichiers) |
| `actionlint` sur `ci.yml` · `docker compose config` | aucun problème |

## Avant / après (mêmes sources, Docker Desktop 29, BuildKit)

| Mesure | Avant (1 étape, partie 17) | Après (2 étapes) | Écart |
| --- | --- | --- | --- |
| Taille de l'image (`docker images`) | 2,7 Go | **2,1 Go** | −22 % |
| Contenu compressé (`docker image inspect .Size`) | 631 Mo | **532 Mo** | −16 % |
| Couche des dépendances | 1,83 Go | **1,33 Go** | −27 % |
| Dépendances installées (`du`) | 1 729 Mo | **1 271 Mo** | −26 % |
| Couches | 13 | 12 | |
| pip dans l'image finale | oui | **non** | |
| Outils de compilation (gcc, strip) dans l'image finale | non | non | |
| Reconstruction après une modification du code | 4 s | 3 s | |
| Reconstruction après une modification de `requirements.lock` | 185 s | 167 s | −10 % (cache pip) |

## Ce qui a été retiré dans l'étape builder (jamais copié dans l'image)

| Élément | Pourquoi on peut le retirer |
| --- | --- |
| Dossiers `tests/` et `test/` des bibliothèques | jamais importés par l'application |
| `torch/include`, `torch/share/cmake` | en-têtes C++ : servent seulement à compiler des extensions |
| Bibliothèques statiques `*.a` | servent seulement à l'édition de liens |
| Symboles de débogage des `*.so` (`strip --strip-unneeded`) | inutiles à l'exécution ; **sauf** dans les dossiers `*.libs` (voir plus bas) |
| pip | l'image n'installe rien après sa construction |
| Cache pip | montage BuildKit (`--mount=type=cache`) : réutilisé d'une construction à l'autre, jamais dans une couche |

## Défaut trouvé et corrigé

| Défaut | Cause | Correction |
| --- | --- | --- |
| L'API ne démarrait plus : « Unable to import required dependency numpy » | `strip` rend illisibles les bibliothèques réparées par auditwheel (`numpy.libs/libscipy_openblas…so` : « ELF load command … not page-aligned ») | `strip` ne touche plus aux dossiers `*.libs` ; la dernière commande de l'étape importe numpy, scipy, scikit-learn, pandas, pyarrow, torch, tokenizers, transformers, sentence-transformers, streamlit, fastapi, uvicorn et fait un calcul : une bibliothèque abîmée fait **échouer le build** au lieu de casser le conteneur |

## Image testée en conteneur (ports 8790 / 8791, image de test séparée)

| Contrôle | Résultat |
| --- | --- |
| `/health` avec le modèle | `ok`, modèle chargé en ~8 s |
| Compte créé dans le conteneur, connexion JWT | OK |
| `/chat` « My VPN keeps disconnecting every 10 minutes » | `solution_proposee` · `reseau` · KB-NET-01 |
| `/chat` « I clicked a phishing link and typed my password » | `escalade_proposee` · `securite` · critique |
| Interface Streamlit (`/_stcore/health`) | `ok` |
| Imports de l'entraînement (`train`, `datasets.construire`, `evaluer`) | OK |
| Utilisateur du conteneur | uid 1000 |
| pip · strip · gcc dans l'image | absents |

## CI (job `docker`)

Nouvelle étape juste après la construction : taille, nombre de couches et `docker history` dans l'onglet Summary ; échec si pip est présent dans l'image finale. Le cache GitHub Actions (`cache-to: type=gha,mode=max`) garde aussi les couches de l'étape builder.
