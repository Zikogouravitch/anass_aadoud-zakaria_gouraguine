"""Récupération du contexte d'une question (context retrieval).

À partir des passages les plus proches dans ChromaDB, on garde ce qui servira de contexte au
LLM (T25), dans cet ordre :

1. on demande `k * 3` candidats, éventuellement d'une seule catégorie ;
2. on retire ceux dont la similarité est sous `score_min` (rien de pertinent : mieux vaut
   s'abstenir que répondre à partir d'un passage hors sujet) ;
3. au plus `max_par_doc` passages par document : la variété des sources passe avant cinq
   morceaux du même guide ;
4. on s'arrête à `k` passages ou à `budget_mots` mots (taille du prompt maîtrisée).

Le contexte se présente comme une liste de blocs « [ID] titre · section » : le LLM ne peut
citer que ces identifiants, ce que T25 vérifiera.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from support_agent.rag.index import IndexVectoriel, Trouve

K = 4
SCORE_MIN = 0.30
MAX_PAR_DOC = 2
BUDGET_MOTS = 400


@dataclass(frozen=True)
class Contexte:
    question: str
    passages: tuple[Trouve, ...]
    ecartes: dict[str, int] = field(default_factory=dict)  # raison -> nombre

    @property
    def vide(self) -> bool:
        return not self.passages

    @property
    def sources(self) -> list[str]:
        """Identifiants des documents cités possibles, dans l'ordre d'apparition."""
        return list(dict.fromkeys(p.doc_id for p in self.passages))

    def texte(self) -> str:
        """Blocs du contexte, prêts à placer dans un prompt."""
        return "\n\n".join(f"[{p.doc_id}] {p.titre} · {p.section}\n{p.texte}"
                           for p in self.passages)


def recuperer(index: IndexVectoriel, question: str, k: int = K,
              categorie: str | None = None, score_min: float = SCORE_MIN,
              max_par_doc: int = MAX_PAR_DOC, budget_mots: int = BUDGET_MOTS) -> Contexte:
    candidats = index.chercher(question, k=k * 3, categorie=categorie)
    gardes: list[Trouve] = []
    par_doc: dict[str, int] = {}
    ecartes = {"score": 0, "document": 0, "budget": 0}
    mots = 0
    for t in candidats:
        if t.score < score_min:
            ecartes["score"] += 1
        elif par_doc.get(t.doc_id, 0) >= max_par_doc:
            ecartes["document"] += 1
        elif len(gardes) >= k or mots + len(t.texte.split()) > budget_mots:
            ecartes["budget"] += 1
        else:
            gardes.append(t)
            par_doc[t.doc_id] = par_doc.get(t.doc_id, 0) + 1
            mots += len(t.texte.split())
    return Contexte(question, tuple(gardes), {r: n for r, n in ecartes.items() if n})
