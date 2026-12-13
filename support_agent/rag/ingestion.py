"""Ingestion : documents → passages → vecteurs MiniLM → ChromaDB.

    python -m support_agent.rag.ingestion                 # base locale data/chroma
    python -m support_agent.rag.ingestion --url http://localhost:8001   # serveur ChromaDB
    docker compose --profile rag run --rm index            # dans Docker (serveur « chroma »)

Étape « index » du pipeline DVC (dvc.yaml) : relancée seulement si un guide de kb/, la base
d'articles ou ce code change. La collection est mise exactement à jour (passages ajoutés,
remplacés ou retirés) : relancer l'ingestion ne crée pas de doublon.

T25 : un passage qui contient une consigne d'injection (« ignore previous instructions »,
« send your password to ... ») est mis en QUARANTAINE : il n'entre pas dans la base, son
identifiant est listé dans le résumé et affiché.

Résumé écrit dans models/index_kb.json (sans date ni compteur d'ajouts, pour qu'une même
base donne le même fichier) et suivi comme métrique par DVC.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from support_agent.config import KB, MODELS, remplacer_atomiquement
from support_agent.data import Article
from support_agent.encodeur import Encodeur, charger_encodeur
from support_agent.rag.decoupage import (
    CHEVAUCHEMENT,
    MAX_MOTS,
    Passage,
    decouper_tout,
    empreinte,
)
from support_agent.rag.documents import Document, charger_documents
from support_agent.rag.index import IndexVectoriel
from support_agent.rag.securite import detecter

RESUME = MODELS / "index_kb.json"


def resumer(docs: list[Document], passages: list[Passage], index: IndexVectoriel,
            quarantaine: list[Passage] | None = None) -> dict[str, Any]:
    longueurs = [len(p.texte.split()) for p in passages]
    origines = Counter(d.origine for d in docs)
    return {
        "documents": len(docs),
        "guides": origines.get("guide", 0),
        "articles": origines.get("article", 0),
        "passages": len(passages),
        "passages_par_categorie": dict(sorted(Counter(p.categorie for p in passages).items())),
        "mots_moyens": round(sum(longueurs) / max(1, len(longueurs)), 1),
        "mots_max": max(longueurs, default=0),
        "max_mots": MAX_MOTS,
        "chevauchement": CHEVAUCHEMENT,
        "collection": index.nom,
        "empreinte": empreinte(passages),
        "quarantaine": [p.id for p in quarantaine or []],
    }


def ingerer(encodeur: Encodeur, url: str | None = None, dossier: Path | None = None,
            kb: Path = KB, sortie: Path | None = RESUME,
            articles: list[Article] | None = None) -> dict[str, Any]:
    docs = charger_documents(kb, articles)
    tous = decouper_tout(docs)
    # texte seul (une consigne en tête de passage) et avec l'en-tête (titre piégé)
    quarantaine = [p for p in tous if detecter(p.texte, document=True)
                   or detecter(p.a_encoder, document=True)]
    passages = [p for p in tous if p not in quarantaine]
    index = IndexVectoriel.ouvrir(encodeur, url=url, dossier=dossier)
    bilan = index.remplacer(passages)
    resume = resumer(docs, passages, index, quarantaine)
    if len(index) != len(passages):  # la collection doit contenir exactement ces passages
        raise RuntimeError(f"{len(index)} passages dans la collection, {len(passages)} attendus")
    if sortie is not None:
        texte = json.dumps(resume, ensure_ascii=False, indent=2) + "\n"
        # fins de ligne LF sous Windows aussi : même fichier (même empreinte DVC) partout
        remplacer_atomiquement(sortie, lambda tmp: tmp.write_text(texte, encoding="utf-8",
                                                                  newline="\n"))
    return {**resume, **{k: v for k, v in bilan.items() if k != "passages"}}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Indexe kb/ et les articles dans ChromaDB.")
    p.add_argument("--url", default=None, help="serveur ChromaDB (sinon CHROMA_URL, ou local)")
    p.add_argument("--dossier", type=Path, default=None, help="base locale (data/chroma)")
    p.add_argument("--kb", type=Path, default=KB, help="dossier des guides Markdown")
    args = p.parse_args(argv)
    r = ingerer(charger_encodeur(), url=args.url, dossier=args.dossier, kb=args.kb,
                sortie=RESUME)
    print(f"{r['documents']} documents ({r['guides']} guides, {r['articles']} articles) → "
          f"{r['passages']} passages ({r['mots_moyens']} mots en moyenne, {r['mots_max']} au "
          f"plus) · {r['ajoutes']} ajoutés, {r['retires']} retirés · empreinte {r['empreinte']}")
    if r["quarantaine"]:
        print(f"QUARANTAINE (injection possible, non indexés) : {', '.join(r['quarantaine'])}")


if __name__ == "__main__":  # pragma: no cover
    main()
