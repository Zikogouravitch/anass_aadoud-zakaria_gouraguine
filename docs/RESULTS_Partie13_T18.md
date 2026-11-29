# Résultats — Partie 13 (T18 : refonte du design de l'interface)

## Tests et qualité du code

Python 3.11, environnement installé depuis `requirements-dev.lock`.

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **288 passed** (18 fichiers de tests, dont `test_design.py` : 25 tests) · couverture **99,73 %** (seuil 95 %) |
| Couverture de l'interface | `app.py`, `composants.py`, `style.py`, `fichier.py`, `statistiques.py` : 100 % |
| `ruff check .` | All checks passed |
| `mypy support_agent tests` | Success: no issues found in 59 source files |
| `actionlint` sur `ci.yml` · `docker compose config` | aucun problème · valide |
| Tests de l'API, du modèle, des tickets, de l'authentification | inchangés, tous verts |

## Pages refaites

| Page | Avant | Après |
| --- | --- | --- |
| Connexion | titre et formulaire | panneau de présentation (3 atouts, F1 0,92 · 57 articles · 0/30 critique manqué) + carte de connexion |
| Navigation | 4 onglets en haut | barre latérale : marque, pages selon le rôle, carte utilisateur, thème, déconnexion |
| Chat — accueil | zone vide | « How can I help you today? » + 4 suggestions cliquables |
| Chat — solution | texte brut | bulle employé ; carte solution (article KB, étapes numérotées, « technician needed if ») ; catégorie, barre de confiance, priorité |
| Chat — brouillon de ticket | tableau de 7 lignes | carte en sections (classification, contexte, description), badge « Not submitted » |
| Chat — ticket créé | bandeau vert | carte de confirmation, numéro mis en valeur, équipe / délai / priorité, bouton « Track this ticket » |
| Track a ticket | titre + 3 tuiles | carte : statut, chronologie Open → In progress → Resolved → Closed, 4 champs, description, note |
| A file of tickets | tuiles, graphiques, tableau brut | KPI, graphiques en cartes, tableau à badges avec recherche, filtres, « critical only », pagination (25), 2 exports |
| Statistics | tuiles et graphiques | cartes KPI avec icônes, graphiques en cartes, derniers avis, tableau des données |

## Thème clair / sombre (mesuré dans Chrome)

| Vérification | Résultat |
| --- | --- |
| Bouton Dark mode → fond de toute l'application | `#f5f6f8` → `#0c0e13` en **0,40 s** |
| Cookie écrit | `sa_theme=dark` (1 an) |
| Après « Sign out » | reste sombre |
| Nouvelle session (nouvel onglet) | sombre dès l'écran de connexion |
| Téléphone (390 px) | aucune barre de défilement horizontale ; barre latérale repliée |

## Contrastes (WCAG 2.x, calculés par `test_design.py` sur les deux thèmes)

| Paire | Clair | Sombre | Seuil |
| --- | --- | --- | --- |
| Texte / fond, cartes, barre latérale | ≥ 15 | ≥ 14 | 7 (AAA) |
| Texte secondaire / fonds | ≥ 7 | ≥ 7 | 4,5 (AA) |
| Texte blanc / bouton principal | 5,4 | 5,4 | 4,5 |
| Badges (succès, alerte, danger, bleu) / leur fond | ≥ 4,5 | ≥ 4,5 | 4,5 |
| Barres des graphiques / carte | ≥ 3 | ≥ 3 | 3 (graphique) |

## Sécurité de l'affichage

| Vérification | Résultat |
| --- | --- |
| `<script>` et `<img onerror>` dans un message, un ticket, un fichier CSV | affichés comme texte (échappés), jamais exécutés |
| Liens dans les articles | cliquables, `rel="noopener noreferrer"` ; `javascript:` jamais transformé en lien |

## Défauts trouvés sur les captures et corrigés

| Défaut | Correction |
| --- | --- |
| Mode sombre : champ de recherche, filtres, interrupteur et fichier importé restaient clairs | sélecteurs de Streamlit 1.67 (`stTextInputRootElement`, `data-variant="pills"`, `stFileChip`) |
| Liens de navigation centrés | alignés à gauche |
| Références d'articles coupées (`KB-` / `NET-01`) dans le tableau et sur mobile | pas de retour à la ligne |
| Mobile : barre latérale ouverte par-dessus la page | repliée automatiquement sur téléphone |

## Docker

| Vérification | Résultat |
| --- | --- |
| `/app/.streamlit/config.toml` dans l'image | présent ; `theme.base = light`, `client.toolbarMode = minimal` |
| Modules de design importables dans le conteneur | oui (feuille de style de 29 ko) |
| Utilisateur du conteneur | uid 1000 |

## Captures

25 images dans `docs/design/` : `avant/` (7, Partie 12), `apres_clair/` (8), `apres_sombre/` (8), `mobile/` (2). Même parcours et mêmes données : connexion, accueil du chat, solution, brouillon, ticket créé, suivi, fichier de 8 tickets, statistiques.
