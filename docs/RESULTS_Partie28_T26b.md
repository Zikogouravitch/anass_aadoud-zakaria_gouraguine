# Résultats — Partie 28 (T26 bis : correctif de la CI avant le tag v1.1.0)

## Défaut

CI du commit de la partie 27 (`99bff1f`), job `modele`, étape « Base vectorielle dans l'onglet Summary (T23) » :

```
support_agent.rag.index.IndexIndisponible: base vectorielle vide : lancer python -m support_agent.rag.ingestion
```

Les jobs `paquet`, `docker`, `exe` et `release` n'ont pas tourné (ils attendent `modele`).

## Cause

En partie 27, `data/chroma` n'est plus une sortie DVC (ChromaDB réécrit ses fichiers même en lecture : `dvc status` voyait l'étape `index` modifiée). Le contenu indexé reste suivi par `models/index_kb.json`, versionné dans Git. Sur un runner neuf, `dvc repro` trouve donc l'étape `index` à jour et ne relance pas l'ingestion : la base vectorielle du runner reste vide. En parties 24 à 26, `data/chroma` était une sortie DVC absente du runner, et `dvc repro` refaisait l'étape. Le défaut n'apparaissait pas en local, où la base existait déjà.

## Correctif

Nouvelle étape du job `modele`, après « Pipeline à jour » (`dvc status`) et avant la recherche :

```bash
python -m support_agent.rag.ingestion
git diff --exit-code models/index_kb.json   # même empreinte que l'étape index de dvc.lock
```

La base est construite sur le runner, et la CI échoue si son résumé (documents, passages, empreinte) diffère de celui versionné. Test : `tests/test_ci.py::test_base_vectorielle_construite_avant_la_recherche` (ordre `dvc status` → ingestion → recherche, et contrôle de l'empreinte).

## Vérification sur le PC (scénario du runner)

| Étape | Résultat |
| --- | --- |
| recherche, base vide | `IndexIndisponible: base vectorielle vide` (erreur de la CI reproduite) |
| ingestion | 67 documents → 221 passages, empreinte `ee6917a22d47` |
| `models/index_kb.json` après ingestion | identique octet pour octet (`git diff` vide) |
| recherche | KB-NET-01#1 (0,739), KB-NET-01#3 (0,709), GUIDE-VPN#5 (0,555) |
| étapes suivantes du job (`predict`, `rapport_ci --verifier`, `evaluation --rapport`) | OK |

Le code de l'application ne change pas : l'exécutable, le `.whl` et le `.tar.gz` 1.1.0 construits en partie 27 restent valables.

## Tests et qualité du code

| Outil | Résultat |
| --- | --- |
| `pytest --cov=support_agent` | **583 passed**, 1 skipped · couverture **99,68 %** |
| `ruff check .` | All checks passed |
| `mypy support_agent tests` | Success: no issues found in 91 source files |
