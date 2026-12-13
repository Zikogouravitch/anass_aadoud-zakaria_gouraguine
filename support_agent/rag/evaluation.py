"""Évaluation du RAG (T26) sur un jeu de questions écrit à la main (data/eval/rag/questions.csv).

    python -m support_agent.rag.evaluation                 # recherche seule (étape DVC eval_rag)
    python -m support_agent.rag.evaluation --llm -n 10     # + génération (Ollama), 10 questions

Le jeu : 54 questions auxquelles la base répond (documents acceptés listés) et 10 auxquelles
elle ne répond pas (hors base ou hors sujet). Les questions sont formulées autrement que les
articles (pas de copie des symptômes).

1. Recherche (sans LLM, reproductible, dans le pipeline DVC et la CI) :
   - hit@1, hit@3, hit@5 : un document accepté parmi les k premiers DOCUMENTS retrouvés ;
   - MRR : moyenne de 1 / rang du premier document accepté ;
   - rappel du contexte : un document accepté dans le contexte donné au LLM ;
   - contexte vide sur les questions sans réponse (abstention dès la recherche) et sur les
     questions avec réponse (abstention à tort).
   Seuils (`SEUILS`) : sous l'un d'eux, la commande échoue, donc `dvc repro` et la CI aussi.
2. Génération (avec Ollama) : statuts, taux de réponse, taux d'abstention sur les questions
   sans réponse, sources correctes (une source citée est acceptée), étapes retirées par les
   contrôles, durée.

Les résultats sont écrits dans models/eval_rag.json (et eval_rag_llm.json) et enregistrés
comme un run MLflow (expérience « agent-support-info-rag ») quand MLflow est installé.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from support_agent.config import EVAL, MODELS, remplacer_atomiquement
from support_agent.data import DonneesInvalides
from support_agent.rag.contexte import recuperer
from support_agent.rag.generation import Generateur
from support_agent.rag.index import IndexVectoriel, Trouve

# sous-dossier : datasets/construire.py lit tous les CSV de data/eval (anti-fuite, colonne
# « text ») ; ces jeux-ci n'ont pas cette colonne et ne doivent pas toucher l'entraînement
FICHIER = EVAL / "rag" / "questions.csv"
SORTIE = MODELS / "eval_rag.json"
SORTIE_LLM = MODELS / "eval_rag_llm.json"
EXPERIENCE = "agent-support-info-rag"
# Seuils de la recherche, fixés sur la première mesure (voir docs/RESULTS_Partie27_T26.md)
# (hit@3 1,0 · MRR 0,972 · rappel 1,0 · 0 contexte vide à tort · 0,8 vide sans réponse) :
# une marge pour les questions ajoutées, une alerte si la recherche se dégrade
SEUILS = {"hit@3": 0.90, "mrr": 0.85, "contexte_rappel": 0.90,
          "contexte_vide_sans_reponse": 0.60, "contexte_vide_a_tort": 0.05}
K_DOCUMENTS = 10


@dataclass(frozen=True)
class Question:
    id: str
    question: str
    categorie: str | None
    attendus: frozenset[str]
    repondable: bool


def charger_questions(chemin: Path = FICHIER) -> list[Question]:
    df = pd.read_csv(chemin, dtype=str, keep_default_na=False)
    manquantes = {"id", "question", "categorie", "docs_attendus", "repondable"} - set(df.columns)
    if manquantes:
        raise DonneesInvalides(f"{chemin.name} : colonnes manquantes {sorted(manquantes)}")
    questions = []
    for r in df.itertuples(index=False):
        attendus = frozenset(d.strip() for d in str(r.docs_attendus).split("|") if d.strip())
        repondable = str(r.repondable).strip() == "1"
        if repondable != bool(attendus):
            raise DonneesInvalides(f"{r.id} : une question avec réponse liste ses documents, "
                                   "une question sans réponse n'en liste aucun")
        questions.append(Question(str(r.id), str(r.question), str(r.categorie) or None,
                                  attendus, repondable))
    if len({q.id for q in questions}) != len(questions):
        raise DonneesInvalides(f"{chemin.name} : identifiants en double")
    return questions


def documents_dans_l_ordre(trouves: list[Trouve]) -> list[str]:
    return list(dict.fromkeys(t.doc_id for t in trouves))


def rang(docs: list[str], attendus: frozenset[str]) -> int | None:
    return next((i for i, d in enumerate(docs, 1) if d in attendus), None)


def _moyenne(valeurs: list[float]) -> float | None:
    return round(sum(valeurs) / len(valeurs), 3) if valeurs else None


def evaluer_recherche(index: IndexVectoriel, questions: list[Question]) -> dict[str, Any]:
    details: list[dict[str, Any]] = []
    for q in questions:
        docs = documents_dans_l_ordre(index.chercher(q.question, k=K_DOCUMENTS * 3))
        contexte = recuperer(index, q.question)
        details.append({"id": q.id, "repondable": q.repondable, "categorie": q.categorie,
                        "rang": rang(docs, q.attendus), "premiers": docs[:3],
                        "contexte": contexte.sources,
                        "contexte_ok": bool(q.attendus & set(contexte.sources))})
    avec = [d for d in details if d["repondable"]]
    sans = [d for d in details if not d["repondable"]]

    def hit(k: int, lignes: list[dict[str, Any]]) -> float | None:
        return _moyenne([float(d["rang"] is not None and d["rang"] <= k) for d in lignes])

    par_categorie = {c: hit(3, [d for d in avec if d["categorie"] == c])
                     for c in sorted({str(d["categorie"]) for d in avec})}
    return {
        "questions": len(details), "avec_reponse": len(avec), "sans_reponse": len(sans),
        "hit@1": hit(1, avec), "hit@3": hit(3, avec), "hit@5": hit(5, avec),
        "mrr": _moyenne([1 / d["rang"] if d["rang"] else 0.0 for d in avec]),
        "contexte_rappel": _moyenne([float(d["contexte_ok"]) for d in avec]),
        "contexte_vide_a_tort": _moyenne([float(not d["contexte"]) for d in avec]),
        "contexte_vide_sans_reponse": _moyenne([float(not d["contexte"]) for d in sans]),
        "hit@3_par_categorie": par_categorie,
        "manques": [d["id"] for d in avec if not (d["rang"] and d["rang"] <= 3)],
        "details": details,
    }


def evaluer_generation(generateur: Generateur, questions: list[Question]) -> dict[str, Any]:
    details: list[dict[str, Any]] = []
    for q in questions:
        g = generateur.repondre(q.question, q.categorie)
        cites = {s["doc_id"] for s in g.sources}
        retirees = sum(1 for r in g.raisons if r.startswith(("citation hors", "étape infidèle")))
        details.append({"id": q.id, "repondable": q.repondable, "statut": g.statut,
                        "sources": sorted(cites), "source_correcte": bool(cites & q.attendus),
                        "etapes": len(g.etapes), "etapes_retirees": retirees,
                        "duree_s": g.duree_s})
    avec = [d for d in details if d["repondable"]]
    sans = [d for d in details if not d["repondable"]]
    repondues = [d for d in avec if d["statut"] == "reponse"]
    durees = sorted(d["duree_s"] for d in details)
    proposees = sum(d["etapes"] + d["etapes_retirees"] for d in details)
    return {
        "questions": len(details),
        "statuts": dict(Counter(d["statut"] for d in details)),
        "taux_reponse": _moyenne([float(d["statut"] == "reponse") for d in avec]),
        "abstention_sans_reponse": _moyenne([float(d["statut"] != "reponse") for d in sans]),
        "sources_correctes": _moyenne([float(d["source_correcte"]) for d in repondues]),
        "etapes_retirees": round(sum(d["etapes_retirees"] for d in details) / proposees, 3)
        if proposees else None,
        "duree_moyenne_s": round(statistics.mean(durees), 2) if durees else None,
        "duree_p95_s": durees[max(0, int(len(durees) * 0.95) - 1)] if durees else None,
        "details": details,
    }


def echecs(resultats: dict[str, Any], seuils: dict[str, float] = SEUILS) -> list[str]:
    """Seuils non tenus (le dernier est un maximum, les autres des minimums)."""
    rates = []
    for nom, seuil in seuils.items():
        valeur = resultats.get(nom)
        maximum = nom == "contexte_vide_a_tort"
        if valeur is None or (valeur > seuil if maximum else valeur < seuil):
            rates.append(f"{nom} = {valeur} ({'≤' if maximum else '≥'} {seuil} attendu)")
    return rates


def journaliser_mlflow(resultats: dict[str, Any], parametres: dict[str, Any]) -> str | None:
    """Un run MLflow avec les mesures (chiffres seuls) ; None si MLflow n'est pas installé."""
    try:
        import mlflow
    except ImportError:
        return None
    from support_agent.registre import uri_suivi

    mlflow.set_tracking_uri(uri_suivi())
    mlflow.set_experiment(EXPERIENCE)
    with mlflow.start_run(run_name="evaluation-rag") as run:
        mlflow.log_params(parametres)
        mlflow.log_metrics({k.replace("@", "_at_"): float(v) for k, v in resultats.items()
                            if isinstance(v, int | float) and not isinstance(v, bool)})
        return str(run.info.run_id)


def ecrire(chemin: Path, donnees: dict[str, Any]) -> None:
    texte = json.dumps(donnees, ensure_ascii=False, indent=2) + "\n"
    remplacer_atomiquement(chemin, lambda tmp: tmp.write_text(texte, encoding="utf-8",
                                                              newline="\n"))


def rapport(r: dict[str, Any]) -> str:
    """Tableau Markdown (onglet Summary de la CI)."""
    lignes = ["## Évaluation du RAG : recherche (T26)", "",
              f"{r['avec_reponse']} questions avec réponse, {r['sans_reponse']} sans.", "",
              "| Mesure | Valeur | Seuil |", "| --- | --- | --- |"]
    for nom in ("hit@1", "hit@3", "hit@5", "mrr", "contexte_rappel", "contexte_vide_a_tort",
                "contexte_vide_sans_reponse"):
        seuil = SEUILS.get(nom)
        sens = "≤" if nom == "contexte_vide_a_tort" else "≥"
        lignes.append(f"| {nom} | {r[nom]} | {f'{sens} {seuil}' if seuil is not None else '—'} |")
    lignes += ["", "| Catégorie | hit@3 |", "| --- | --- |"]
    lignes += [f"| {c} | {v} |" for c, v in r["hit@3_par_categorie"].items()]
    if r["manques"]:
        lignes += ["", f"Hors du top 3 : {', '.join(r['manques'])}"]
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> int:
    from support_agent.encodeur import charger_encodeur
    from support_agent.rag.llm import ClientOllama

    p = argparse.ArgumentParser(description="Évaluation du RAG (recherche, et génération).")
    p.add_argument("--llm", action="store_true", help="évaluer aussi la génération (Ollama)")
    p.add_argument("-n", "--echantillon", type=int, default=0,
                   help="génération sur les n premières questions avec réponse + 3 sans")
    p.add_argument("--rapport", action="store_true",
                   help="tableau Markdown de la dernière évaluation (models/eval_rag.json)")
    p.add_argument("--sans-mlflow", action="store_true")
    args = p.parse_args(argv)
    if args.rapport:
        print(rapport(json.loads(SORTIE.read_text(encoding="utf-8"))))
        return 0
    questions = charger_questions()
    index = IndexVectoriel.ouvrir(charger_encodeur())
    r = evaluer_recherche(index, questions)
    ecrire(SORTIE, r)
    print(rapport(r))
    if not args.sans_mlflow and os.environ.get("MLFLOW_DESACTIVE") != "1":
        run = journaliser_mlflow({k: v for k, v in r.items() if k != "details"},
                                 {"jeu": FICHIER.name, "questions": len(questions),
                                  "k_documents": K_DOCUMENTS})
        if run:
            print(f"\nRun MLflow {run} (expérience {EXPERIENCE})")
    if args.llm:
        choix = questions
        if args.echantillon:
            choix = ([q for q in questions if q.repondable][:args.echantillon]
                     + [q for q in questions if not q.repondable][:3])
        client = ClientOllama()
        try:
            g = evaluer_generation(Generateur(index, client), choix)
        finally:
            client.fermer()
        g["modele"] = client.modele
        ecrire(SORTIE_LLM, g)
        print(json.dumps({k: v for k, v in g.items() if k != "details"}, ensure_ascii=False,
                         indent=2))
    rates = echecs(r)
    for raison in rates:
        print(f"SEUIL NON TENU : {raison}", file=sys.stderr)
    return 1 if rates else 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
