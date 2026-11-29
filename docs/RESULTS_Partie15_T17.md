# Résultats — Partie 15 (T17 : exécutable Windows)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock` ; PyInstaller 6.22.3.

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **315 passed** (20 fichiers de tests, dont `test_lanceur.py` : 12 tests, et le test des notes de version) · couverture **99,74 %** (seuil 95 %) |
| Couverture de `lanceur.py` · `cli.py` | 100 % · 100 % |
| `ruff check .` | All checks passed |
| `mypy support_agent tests setup.py windows/SupportAgent.py` | Success: no issues found in 65 source files |
| `actionlint` sur `ci.yml` | aucun problème |

## Construction (`pyinstaller windows/SupportAgent.spec`)

| Mesure | Valeur |
| --- | --- |
| Durée | ~6 min |
| Dossier `SupportAgent/` (exe + `_internal`) | 889 Mo, dont torch 370 Mo, MiniLM 88 Mo, modèle 14 Mo |
| `SupportAgent-0.15.0-windows.zip` | **566 Mo** (limite d'un fichier de Release GitHub : 2 Go) |
| Livré dedans | modèle entraîné, MiniLM, base de connaissances, jeux d'évaluation, thème, icône |
| Pas livré | `.env`, comptes, tickets, trace du jeu indépendant |

## Lancement sans Python (PATH réduit à `C:\Windows`, dossier vide, données neuves)

| Étape | Résultat |
| --- | --- |
| Démarrage → modèle chargé | **24 s** |
| Écoute réseau | `127.0.0.1:8781` et `127.0.0.1:8521` seulement : aucune alerte du pare-feu |
| 1er lancement | comptes `employe` et `technicien` créés, mots de passe affichés et écrits dans `comptes_demo.txt` |
| Chrome : employé → suggestion « My VPN keeps disconnecting every 10 minutes » | carte solution **KB-NET-01** |
| Chrome : technicien → Statistics | page affichée, thème clair appliqué (fond `#f5f6f8`) |

## Défauts trouvés au 1er essai réel et corrigés

| Défaut | Cause | Correction | Vérifié par |
| --- | --- | --- | --- |
| Alerte « réseaux publics » du pare-feu Windows | l'interface écoutait sur toutes les cartes (`::`) | écoute sur `127.0.0.1` seulement | `test_options_de_l_interface` + lancement réel |
| Interface sur le port 8501 au lieu de celui demandé, journaux DEBUG, mode développement | options Streamlit passées sans être chargées | `bootstrap.load_config_options` avant `bootstrap.run` | idem |
| « modèle chargé : non » affiché alors qu'il chargeait | le lanceur n'attendait que `/health` | attend aussi `modele_charge` quand le modèle est livré | `test_attendre_le_modele` |

## Job `exe` de la CI (Windows)

Construit l'exe avec le modèle du job `modele`, le lance avec un PATH sans Python, vérifie le chargement du modèle, l'interface, la connexion avec le compte de démo et `/chat` (KB-NET-01), puis zippe ; le zip est joint à la Release (tag `v*`) avec le `.whl` et le `.tar.gz`.

## Notes de version

| Élément | Résultat |
| --- | --- |
| `docs/releases/v0.14.0.md`, `docs/releases/v0.15.0.md` | Ajouté, Contenu, Installation, Résultats, Limites connues |
| Job `release` | publie ces notes (`--notes-file`) suivies du lien « Full Changelog » ; refuse de publier si le fichier de la version manque |
