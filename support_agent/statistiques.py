"""Statistiques de l'agent (F3) : incidents, résolution, tickets et avis.

Chaque conversation compte une fois, avec son dernier état. Le taux de résolution est la
part des incidents informatiques terminés que l'agent a résolus sans technicien :
    résolus / (résolus + tickets créés + escalades refusées)
Les conversations hors sujet ou encore en cours ne sont pas comptées dans ce taux.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

from support_agent.avis import Avis
from support_agent.config import CATEGORIES, HORS_SUJET, INDETERMINE
from support_agent.conversation import Conversation, Etat
from support_agent.tickets import ACTIFS, Ticket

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


def gestion_tickets(tickets: list[Ticket], a: datetime | None = None) -> dict[str, Any]:
    """T24 : file d'attente et délais.

    - en retard : encore `ouvert` après l'échéance de prise en charge ;
    - SLA respecté : part des tickets pris en charge avant leur échéance ;
    - durée de résolution : de la création au (dernier) passage à `resolu`, en heures.
    """
    actifs = [t for t in tickets if t.statut in ACTIFS]
    pris = [t for t in tickets if t.sla_respecte() is not None]
    dans_les_delais = sum(bool(t.sla_respecte()) for t in pris)
    durees = [d for t in tickets if (d := t.duree_resolution_h()) is not None]
    return {
        "actifs": len(actifs),
        "en_retard": sum(t.en_retard(a) for t in tickets),
        "non_assignes": sum(not t.assigne for t in actifs),
        "par_assigne": _compter([t.assigne or "—" for t in actifs]),
        "sla": {"pris_en_charge": len(pris), "dans_les_delais": dans_les_delais,
                "taux": _taux(dans_les_delais, len(pris))},
        "resolution_moyenne_h": round(sum(durees) / len(durees), 1) if durees else None,
        "rouverts": sum(any(e.get("action") == "reouverture" for e in t.historique)
                        for t in tickets),
    }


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
            **gestion_tickets(tickets),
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
