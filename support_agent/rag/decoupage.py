"""Découpage des documents en passages (chunking).

Règles, dans cet ordre :

1. un passage ne mélange jamais deux sections (« Steps » et « Symptoms » restent séparés) ;
2. dans une section, on regroupe les blocs (paragraphe, élément de liste, étape numérotée)
   tant que le passage reste sous `max_mots` : une étape n'est jamais coupée en deux ;
3. un bloc plus long que `max_mots` est coupé en fenêtres de `max_mots` mots qui se
   chevauchent de `chevauchement` mots (la phrase coupée reste lisible dans l'une des deux).

MiniLM lit au plus 128 jetons (~90 mots anglais) : `max_mots` = 90 par défaut, sinon la fin
d'un passage serait ignorée par l'encodeur. Le texte encodé commence par le titre du
document et de la section (en-tête de contexte) : « Steps » seul ne dit pas de quoi il parle.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from support_agent.rag.documents import Document, Section

MAX_MOTS = 90
CHEVAUCHEMENT = 15
# début d'un bloc : ligne vide, élément de liste (« - », « * ») ou étape numérotée (« 3. »)
_DEBUT_BLOC = re.compile(r"^\s*(?:[-*]\s+|\d+[.)]\s+)")


@dataclass(frozen=True)
class Passage:
    id: str  # « KB-NET-01#2 » : document et rang du passage
    doc_id: str
    titre: str
    section: str
    categorie: str
    origine: str
    source: str
    rang: int
    texte: str

    @property
    def a_encoder(self) -> str:
        """Texte donné à l'encodeur : en-tête de contexte + contenu."""
        return f"{self.titre}. {self.section}. {self.texte}"

    def metadonnees(self) -> dict[str, str | int]:
        return {"doc_id": self.doc_id, "titre": self.titre, "section": self.section,
                "categorie": self.categorie, "origine": self.origine, "source": self.source,
                "rang": self.rang}


def mots(texte: str) -> int:
    return len(texte.split())


def blocs(texte: str) -> list[str]:
    """Paragraphes et éléments de liste ; les lignes de suite d'un élément restent avec lui."""
    sortie: list[str] = []
    courant: list[str] = []
    for ligne in texte.splitlines():
        if not ligne.strip() or _DEBUT_BLOC.match(ligne):
            if courant:
                sortie.append(" ".join(courant))
            courant = [ligne.strip()] if ligne.strip() else []
        else:
            courant.append(ligne.strip())
    if courant:
        sortie.append(" ".join(courant))
    return sortie


def fenetres(texte: str, max_mots: int = MAX_MOTS, chevauchement: int = CHEVAUCHEMENT
             ) -> list[str]:
    """Un bloc trop long en fenêtres de `max_mots` mots, avec chevauchement."""
    if not 0 <= chevauchement < max_mots:
        raise ValueError("il faut 0 <= chevauchement < max_mots")
    liste = texte.split()
    if len(liste) <= max_mots:
        return [texte]
    pas = max_mots - chevauchement
    debuts = range(0, len(liste) - chevauchement, pas)
    return [" ".join(liste[d:d + max_mots]) for d in debuts]


def decouper_section(section: Section, max_mots: int = MAX_MOTS,
                     chevauchement: int = CHEVAUCHEMENT) -> list[str]:
    morceaux: list[str] = []
    courant: list[str] = []
    for bloc in blocs(section.texte):
        for part in fenetres(bloc, max_mots, chevauchement):
            if courant and mots(" ".join([*courant, part])) > max_mots:
                morceaux.append("\n".join(courant))
                courant = []
            courant.append(part)
    if courant:
        morceaux.append("\n".join(courant))
    return morceaux


def decouper(doc: Document, max_mots: int = MAX_MOTS, chevauchement: int = CHEVAUCHEMENT
             ) -> list[Passage]:
    passages: list[Passage] = []
    for section in doc.sections:
        for texte in decouper_section(section, max_mots, chevauchement):
            passages.append(Passage(f"{doc.id}#{len(passages) + 1}", doc.id, doc.titre,
                                    section.titre, doc.categorie, doc.origine, doc.source,
                                    len(passages) + 1, texte))
    return passages


def decouper_tout(docs: list[Document], max_mots: int = MAX_MOTS,
                  chevauchement: int = CHEVAUCHEMENT) -> list[Passage]:
    return [p for d in docs for p in decouper(d, max_mots, chevauchement)]


def empreinte(passages: list[Passage]) -> str:
    """Empreinte du contenu indexé : change si un passage, son texte ou son ordre change."""
    h = hashlib.sha256()
    for p in passages:
        h.update(f"{p.id}\x1f{p.categorie}\x1f{p.a_encoder}\x1e".encode())
    return h.hexdigest()[:12]
