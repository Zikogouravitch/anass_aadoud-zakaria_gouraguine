"""Statistiques de l'agent (F3) : incidents, résolution, tickets et avis.

Chaque conversation compte une fois, avec son dernier état. Le taux de résolution est la
part des incidents informatiques terminés que l'agent a résolus sans technicien :
    résolus / (résolus + tickets créés + escalades refusées)
Les conversations hors sujet ou encore en cours ne sont pas comptées dans ce taux.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from support_agent.avis import Avis
from support_agent.config import CATEGORIES, HORS_SUJET, INDETERMINE
from support_agent.conversation import Conversation, Etat
from support_agent.tickets import Ticket

TERMINES = {Etat.RESOLUE, Etat.TICKET_CREE, Etat.FERMEE}
EN_COURS = {Etat.NOUVELLE, Etat.ATTENTE_PRECISION, Etat.SOLUTION_PROPOSEE,
            Etat.ESCALADE_PROPOSEE}
ORDRE_CATEGORIES = [*CATEGORIES, INDETERMINE]


def _compter(valeurs: list[str], ordre: list[str] | None = None) -> dict[str, int]:
    """Compteurs dans un ordre stable (celui donné, puis les autres), zéros compris."""
    c = Counter(valeurs)
    cles = list(ordre or []) + sorted(k for k in c if k not in (ordre or []))
    return {k: c.get(k, 0) for k in cles}


def _taux(n: int, total: int) -> float | None:
    return round(n / total, 3) if total else None


def calculer(conversations: list[Conversation], tickets: list[Ticket],
             avis: list[Avis]) -> dict[str, Any]:
    etats = [c.etat for c in conversations]
    incidents = [c for c in conversations
                 if c.prediction and c.prediction.get("categorie") != HORS_SUJET]
    termines = [c for c in incidents if c.etat in TERMINES]
    resolus = sum(c.etat == Etat.RESOLUE for c in termines)
    utiles = sum(a.utile for a in avis)
    # du plus récent au plus ancien ; à date égale, l'ordre d'enregistrement départage
    commentaires = [a for _, a in sorted(
        ((i, a) for i, a in enumerate(avis) if a.commentaire.strip()),
        key=lambda ia: (ia[1].date, ia[0]), reverse=True)][:5]
    return {
        "conversations": {
            "total": len(conversations),
            "incidents": len(incidents),
            "hors_sujet": sum(e == Etat.HORS_SUJET for e in etats),
            "en_cours": sum(e in EN_COURS for e in etats),
            "par_etat": _compter([str(e) for e in etats]),
        },
        "incidents_par_categorie": _compter(
            [str((c.prediction or {}).get("categorie")) for c in incidents], ORDRE_CATEGORIES),
        "resolution": {
            "termines": len(termines),
            "resolus_par_agent": resolus,
            "taux": _taux(resolus, len(termines)),
        },
        "tickets": {
            "total": len(tickets),
            "critiques": sum(t.critique for t in tickets),
            "par_categorie": _compter([t.categorie for t in tickets], ORDRE_CATEGORIES),
            "par_priorite": _compter([t.priorite for t in tickets], ["high", "medium", "low"]),
            "par_statut": _compter([str(t.statut) for t in tickets],
                                   ["ouvert", "en_cours", "resolu", "ferme"]),
            "par_groupe": _compter([t.groupe for t in tickets]),
        },
        "avis": {
            "total": len(avis),
            "utiles": utiles,
            "taux_utiles": _taux(utiles, len(avis)),
            "derniers_commentaires": [
                {"date": a.date, "utile": a.utile, "commentaire": a.commentaire,
                 "categorie": a.categorie} for a in commentaires
            ],
        },
    }
