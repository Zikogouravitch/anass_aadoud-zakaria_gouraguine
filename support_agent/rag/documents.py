"""Documents de la base de connaissances : guides Markdown (kb/) et articles (CSV).

Un guide est un fichier Markdown avec un en-tête entre deux lignes « --- » :

    ---
    id: GUIDE-VPN
    titre: Remote access with the company VPN
    categorie: reseau
    source: IT handbook, chapter 3
    ---
    ## First connection
    ...

Chaque section « ## » devient une section du document. Les 57 articles du CSV restent la
source des étapes proposées par l'agent ; ils sont aussi convertis en documents (symptômes,
étapes, quand appeler un technicien) pour que la recherche couvre toute la base.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from support_agent.config import CATEGORIES, KB
from support_agent.data import Article, DonneesInvalides, charger_base

ID_GUIDE = re.compile(r"^GUIDE-[A-Z0-9]+(?:-[A-Z0-9]+)*$")
CHAMPS = ("id", "titre", "categorie")


@dataclass(frozen=True)
class Section:
    titre: str
    texte: str


@dataclass(frozen=True)
class Document:
    id: str
    titre: str
    categorie: str
    source: str
    sections: tuple[Section, ...]
    origine: str  # « guide » (kb/*.md) ou « article » (CSV)


def lire_guide(chemin: Path) -> Document:
    """Un guide Markdown ; une erreur de format arrête l'ingestion avec le nom du fichier."""
    texte = chemin.read_text(encoding="utf-8").replace("\r\n", "\n")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", texte, re.S)
    if m is None:
        raise DonneesInvalides(f"{chemin.name} : en-tête « --- » manquant")
    entete: dict[str, str] = {}
    for ligne in m.group(1).splitlines():
        if ligne.strip():
            cle, sep, valeur = ligne.partition(":")
            if not sep:
                raise DonneesInvalides(f"{chemin.name} : ligne d'en-tête invalide « {ligne} »")
            entete[cle.strip()] = valeur.strip()
    manquants = [c for c in CHAMPS if not entete.get(c)]
    if manquants:
        raise DonneesInvalides(f"{chemin.name} : champs manquants {manquants}")
    if not ID_GUIDE.match(entete["id"]):
        raise DonneesInvalides(f"{chemin.name} : identifiant « {entete['id']} » invalide "
                               "(attendu : GUIDE-XXX)")
    if entete["categorie"] not in CATEGORIES:
        raise DonneesInvalides(f"{chemin.name} : catégorie « {entete['categorie']} » inconnue")
    sections = _sections(m.group(2))
    if not sections:
        raise DonneesInvalides(f"{chemin.name} : aucune section « ## »")
    return Document(entete["id"], entete["titre"], entete["categorie"],
                    entete.get("source", ""), sections, "guide")


def _sections(corps: str) -> tuple[Section, ...]:
    """Découpe le corps sur les titres « ## » ; le texte avant le premier titre est ignoré."""
    sections: list[Section] = []
    titre: str | None = None
    lignes: list[str] = []
    for ligne in [*corps.splitlines(), "## "]:  # titre sentinelle : ferme la dernière section
        if ligne.startswith("## "):
            if titre is not None and "\n".join(lignes).strip():
                sections.append(Section(titre, "\n".join(lignes).strip()))
            titre, lignes = ligne[3:].strip(), []
        else:
            lignes.append(ligne)
    return tuple(sections)


def depuis_article(a: Article) -> Document:
    """Un article du CSV sous forme de document à trois sections."""
    symptomes = "\n".join(f"- {s.strip()}" for s in a.symptomes.split(";") if s.strip())
    etapes = "\n".join(f"{i}. {e}" for i, e in enumerate(a.etapes, 1))
    sections = [Section("Symptoms", symptomes), Section("Steps", etapes)]
    if a.escalade_si.strip():
        sections.append(Section("When to call a technician", a.escalade_si.strip()))
    return Document(a.id, a.titre, a.categorie, a.source, tuple(sections), "article")


def charger_documents(dossier: Path = KB, articles: list[Article] | None = None
                      ) -> list[Document]:
    """Guides de `dossier` (triés par nom, README.md exclu) puis articles ; identifiants
    uniques."""
    fichiers = sorted(p for p in dossier.glob("*.md") if p.name.lower() != "readme.md")
    guides = [lire_guide(p) for p in fichiers] if dossier.is_dir() else []
    docs = guides + [depuis_article(a) for a in (charger_base() if articles is None
                                                  else articles)]
    vus: set[str] = set()
    for d in docs:
        if d.id in vus:
            raise DonneesInvalides(f"identifiant de document en double : {d.id}")
        vus.add(d.id)
    return docs
