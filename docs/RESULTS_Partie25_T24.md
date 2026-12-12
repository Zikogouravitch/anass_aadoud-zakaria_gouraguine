# Résultats — Partie 25 (T24 : gestion des tickets, brouillon en sortie structurée)

## Cycle de vie et règles

| Règle | Vérifié par |
| --- | --- |
| Transitions permises (`ouvert` → `en_cours` / `resolu` / `ferme`, `en_cours` → `ouvert` / `resolu` / `ferme`, `resolu` → `en_cours` / `ferme`, `ferme` définitif) | tests + API (409 « interdit ; possible : ... ») |
| Note obligatoire pour `resolu` et `ferme` | tests + API (409) + interface (refus avant l'appel) |
| Réouverture par l'auteur, ticket résolu depuis moins de 7 jours, raison obligatoire | tests (8 jours : refusé ; 2 jours : `ouvert`) + API (technicien : 403, autre employé : 404) |
| Historique daté avec l'auteur (création, statut, assignation, note, commentaire, réouverture) | tests + Docker |
| Échéance de prise en charge : 4 h · 1 jour ouvré · 3 jours ouvrés (week-end sauté) | tests (vendredi + 1 jour ouvré = lundi) |
| Tickets écrits avant T24 relus (échéance recalculée, champs inconnus ignorés) | tests |
| Export CSV : UTF-8 avec BOM, cellules `= + - @` neutralisées | tests + Docker |

## Docker (étape T24 de la CI rejouée sur le PC, image de la partie 25)

| Contrôle | Résultat |
| --- | --- |
| Ticket créé par l'employé | INC-00001 · résumé « My VPN keeps disconnecting every 10 minutes » |
| Résoudre sans note | 409 |
| PATCH par un employé | 403 |
| Réouverture par l'employé | `ouvert` |
| Historique | creation → assignation → statut → statut → reouverture |
| Export CSV | 2 lignes (en-tête + ticket) |

## Brouillon en sortie structurée (Ollama dans Docker, CPU, 6 messages)

Schéma `FaitsTicket` (Pydantic → JSON Schema imposé à Ollama), puis garde-fous.

| Message (début) | qwen2.5:3b, après garde-fous | Durée |
| --- | --- | --- |
| Since Monday my laptop shows error 0x80070005… | « error 0x80070005 when installing Teams » · laptop · 0x80070005 · moi | 5,8 s |
| Outlook keeps asking for my password… my colleagues have the same problem | résumé du LLM traduit en français → **remplacé** par la phrase de l'employé · plusieurs | 6,1 s |
| My VPN keeps disconnecting every 10 minutes… | « My VPN keeps disconnecting every 10 minutes » · VPN · moi | 5,2 s |
| Nobody can open the HR portal, it says HTTP 503… | « HTTP 503 Service Unavailable » · HR portal · HTTP 503 Service Unavailable · tout le monde | 5,6 s |
| The printer on the 3rd floor is offline… | « printer offline » · printer · moi | 4,3 s |
| I clicked a link in a strange email and typed my password | contresens du LLM (« password entered incorrectly ») → **remplacé** par la phrase de l'employé | 4,8 s |

Ce que les essais ont fait ajouter (chaque cas est un test) :

| Défaut observé | Garde-fou |
| --- | --- |
| qwen2.5:0.5b : « I have tried to enter the password » inventé | une étape « déjà faite » doit tirer 60 % de ses mots du texte |
| qwen2.5:0.5b : « moi » alors que « my colleagues have the same problem » | personnes touchées lues dans le texte quand il est explicite |
| qwen2.5:3b : résumé traduit en français, ou contresens | résumé gardé seulement si la moitié de ses mots vient du texte |
| message d'erreur ou date absents du texte | retirés |

Sans LLM (`OLLAMA_ACTIVE=false`, serveur arrêté, réponse invalide) : résumé = première phrase, aucun détail, ticket créé de la même façon.

## Pipeline DVC

L'étape `bilan` relue avec le code de la partie 25 : `models/bilan_tickets.json` **identique octet pour octet** (10 tickets créés / 10 attendus, 10 corrects, 29/30 conversations conformes). `dvc.lock` : empreintes de `conversation.py` et `tickets.py` mises à jour ; le modèle et le champion ne changent pas.

## Tests et qualité du code

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **475 passed**, 1 skipped (DVC hors dépôt Git) · couverture **99,65 %** (`tickets.py`, `extraction.py`, `ui/file_tickets.py` : 100 %) |
| `ruff check .` | All checks passed |
| `mypy support_agent tests` | Success: no issues found in 84 source files |
