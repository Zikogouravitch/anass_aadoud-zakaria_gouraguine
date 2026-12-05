# Résultats — Partie 20 (T12 : mesure finale sur le jeu indépendant)

Mesure faite **une seule fois** le 2026-11-29 (`python -m support_agent.evaluer independant --final`), tracée dans `models/independant_lu.json` (empreinte du jeu `551850fd07a2`). Le modèle n'a pas été modifié après cette lecture.

Cette partie reporte la mesure sur le projet de la partie 19 (DVC, MLflow, Docker multi-étapes, secrets). **Le jeu indépendant n'a pas été relu** : une seconde lecture serait refusée, et elle fausserait la mesure.

## La mesure vaut pour le champion actuel

Depuis la mesure, le modèle a été réentraîné par le pipeline DVC (parties 16 à 19), avec de nouvelles versions de bibliothèques en partie 19. Le fichier `.joblib` change à chaque entraînement (ordre interne), donc on compare **les prédictions** sur les 120 messages de **validation** (jamais sur le jeu indépendant) :

| Modèle | Fichier (`sha256`) | Empreinte des prédictions (validation) | F1 · top-1 · top-3 · critiques manqués |
| --- | --- | --- | --- |
| Modèle mesuré en T12 (2026-11-29) | `915a7a5bb65c` | `f434e94a99c2` | 0,917 · 0,848 · 0,962 · 0 / 30 |
| Champion du registre MLflow (version 1, pipeline DVC, partie 19) | `db184cc602fd` | `f434e94a99c2` | 0,917 · 0,848 · 0,962 · 0 / 30 |

Mêmes prédictions sur chaque message, mêmes hyperparamètres (C 1.0 · seuil 0.5 · min_df 2), jeu indépendant inchangé (`551850fd07a2`) : la mesure finale ci-dessous **est celle du champion**. Le lien est enregistré dans `models/mesure_finale.json` et vérifié par un test.

## Modèle mesuré

| Contrôle | Résultat |
| --- | --- |
| Données reconstruites, modèle réentraîné (code de la version 0.15.0) | 10 721 lignes |
| Test sur 20 % tenus à part (`metrics.json`) | F1 macro 0,89 · exactitude 0,892 (identique aux parties précédentes) |
| Validation relancée avant la lecture finale | F1 0,917 · top-1 0,848 · top-3 0,962 · 0 / 30 : **identique à T7**, donc même modèle |
| Même fichier modèle pour la validation et la mesure finale | empreintes égales (`eval_*.json`) |

## Tableau final et comparaison avec la mesure de départ

| Mesure | Départ T7 (validation, 120) | **Final T12 (indépendant, 126)** | Objectif fiche | Final |
| --- | --- | --- | --- | --- |
| **F1 macro** | 0,917 | **0,82** | ≥ 0,85 | ✗ |
| Exactitude | 0,917 | 0,825 | — | |
| **Bon article en top-1** | 0,848 | **0,812** | ≥ 0,75 | ✔ |
| **Bon article en top-3** | 0,962 | **0,973** | ≥ 0,90 | ✔ |
| **Cas critiques manqués** | 0 / 30 | **6 / 32** | ≤ 1 | ✗ |
| Hors sujet refusés | 12 / 15 (80 %) | 10 / 14 (71 %), refus à tort : 0 | ≥ 90 % | ✗ |
| Abstention (`INDETERMINE`) | 8,3 % | 10,3 % | — | |
| Exactitude des réponses données | 0,936 | 0,867 | — | |
| Temps moyen par message | 13,7 ms | 15,7 ms | — | |

## Par classe (F1)

| Classe | Départ T7 | Final T12 | Écart |
| --- | --- | --- | --- |
| `facturation` | 0,968 | 0,970 | = |
| `reseau` | 0,929 | 0,875 | −0,05 |
| `logiciel` | 0,897 | 0,833 | −0,06 |
| `hors_sujet` | 0,889 | 0,833 | −0,06 |
| `compte_acces` | 0,903 | 0,824 | −0,08 |
| `materiel` | 0,857 | 0,800 | −0,06 |
| `securite` | 0,968 | 0,759 | −0,21 |
| `panne_service` | 0,929 | **0,667** (rappel 0,50) | −0,26 |

## Par difficulté (exactitude, nombre de lignes)

| Difficulté | Départ T7 | Final T12 |
| --- | --- | --- |
| Simple | 0,97 (99) | 0,883 (94) |
| Texte court | 1,00 (3) | 1,00 (2) |
| Texte vague | 1,00 (4) | 1,00 (5) |
| Faute de frappe | — | 0,857 (7) |
| Incident mêlé | — | 0,667 (3) |
| Négation | 0,50 (2) | 0,50 (6) |
| Vocabulaire partagé | 0,50 (12) | 0,333 (9) |

## Cas critiques (32 messages)

| | Nombre |
| --- | --- |
| Bien classés par le modèle | 19 |
| Mal classés, mais rattrapés par les règles d'escalade (mots-clés) | 7 |
| **Manqués** (ni classés critiques ni rattrapés) | **6** |

Les 13 messages critiques mal classés (tirés des erreurs enregistrées ; le jeu n'est pas relu pour savoir lesquels sont les 6 manqués) :

| Attendu → prédit | Message |
| --- | --- |
| panne_service → logiciel | The online store is not loading for any customer |
| panne_service → compte_acces | Nobody on the team can sign in to Windows |
| panne_service → logiciel | Microsoft Teams is down for the entire office |
| panne_service → materiel | The phone switchboard is not working at all |
| panne_service → facturation | Card payments fail for all our customers |
| panne_service → INDETERMINE | SharePoint returns error 503 for all users |
| panne_service → INDETERMINE | It's not only my PC, the whole department can't use the ERP |
| panne_service → INDETERMINE | The ERP is donw for evryone in the compny |
| securite → compte_acces | There's a sign-in from a device I don't recognize on my account |
| securite → logiciel | TeamViewer was installed on my computer without my knowledge |
| securite → INDETERMINE | I left my laptop in a taxi |
| securite → materiel | My mouse moves by itself and windows open on their own |
| securite → logiciel | Excel crashed after I opened the attachment and now the antivirus is screaming |

**Lecture** : le modèle classe d'après **le service cité** (Teams → logiciel, paiement → facturation, Windows → compte) au lieu de **l'ampleur** (« for all users », « the entire office ») qui fait une panne générale. Un incident de sécurité décrit sans mot-clé (vol, prise de contrôle à distance) est rangé dans la catégorie de l'objet cité.

## Bilan des 30 conversations (avec le modèle final)

10 tickets créés / 10 attendus · 10 corrects · 0 en trop · 0 manqué · conversations conformes 29 / 30 (C21 : demande une précision au lieu de résoudre à l'essai 2) — identique aux parties précédentes.

## Ce qui en découle

| Constat | Suite proposée (version suivante, **mesurée sur un nouveau jeu jamais lu**) |
| --- | --- |
| Pannes générales mal reconnues (rappel 0,50) | règle d'escalade sur l'ampleur (« all users », « whole office », « entire », « nobody », « everyone ») |
| Sécurité sans mot-clé | exemples d'entraînement : appareil inconnu, logiciel installé à son insu, matériel perdu, contrôle à distance |
| Écart validation → indépendant (F1 −0,10) | la validation a servi à régler le modèle : elle surestimait ; le jeu indépendant donne la vraie mesure |

Ces corrections ne sont **pas** faites ici : régler le modèle sur ce jeu fausserait la mesure.

## Ce qui a changé dans le projet (par rapport à la partie 19)

| Élément | Changement |
| --- | --- |
| `models/eval_independant.json`, `models/independant_lu.json` | mesure finale et trace de l'unique lecture (fichiers d'origine, non modifiés) |
| `models/mesure_finale.json` | nouveau : lien entre le modèle mesuré, le champion du registre et le modèle du pipeline (mêmes prédictions) |
| Écran de connexion | chiffres de la mesure finale : 57 articles · **F1 0.82** sur tickets jamais vus · **97 %** bon article en top 3 (avant : 0.92 et 0 / 30, chiffres de la validation) |
| README | tableau départ / final, section « Mesures » |
| Tests | `test_mesure_finale.py` : une seule lecture, seconde lecture refusée, jeu inchangé, chiffres affichés = mesure finale, **la mesure vaut pour le champion** |
| `metrics.json`, `eval_validation.json`, `bilan_tickets.json` | inchangés : produits par le pipeline DVC (partie 19), mêmes valeurs que lors de la mesure |
