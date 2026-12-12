"""Recherche par similarité dans la base vectorielle.

    python -m support_agent.rag.recherche "My VPN keeps disconnecting"
    python -m support_agent.rag.recherche "cannot sign in" --categorie compte_acces -k 3
    python -m support_agent.rag.recherche "printer offline" --contexte   # contexte retenu
"""

from __future__ import annotations

import argparse
from pathlib import Path

from support_agent.config import CATEGORIES
from support_agent.encodeur import Encodeur, charger_encodeur
from support_agent.rag.contexte import recuperer
from support_agent.rag.index import IndexVectoriel


def afficher(question: str, encodeur: Encodeur, k: int = 4, categorie: str | None = None,
             contexte: bool = False, url: str | None = None, dossier: Path | None = None
             ) -> str:
    index = IndexVectoriel.ouvrir(encodeur, url=url, dossier=dossier)
    if contexte:
        c = recuperer(index, question, k=k, categorie=categorie)
        ecartes = ", ".join(f"{n} ({r})" for r, n in c.ecartes.items()) or "aucun"
        tete = f"Contexte : {len(c.passages)} passages, sources {c.sources}, écartés : {ecartes}"
        return tete + "\n\n" + (c.texte() or "(vide : l'agent devra s'abstenir)")
    lignes = [f"{t.score:.3f}  {t.id:<16} {t.categorie:<13} {t.titre} · {t.section}"
              for t in index.chercher(question, k=k, categorie=categorie)]
    return "\n".join(lignes)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Passages les plus proches d'une question.")
    p.add_argument("question")
    p.add_argument("-k", type=int, default=4)
    p.add_argument("--categorie", choices=CATEGORIES, default=None)
    p.add_argument("--contexte", action="store_true", help="contexte retenu pour le LLM")
    p.add_argument("--url", default=None)
    p.add_argument("--dossier", type=Path, default=None)
    args = p.parse_args(argv)
    print(afficher(args.question, charger_encodeur(), args.k, args.categorie, args.contexte,
                   args.url, args.dossier))


if __name__ == "__main__":  # pragma: no cover
    main()
