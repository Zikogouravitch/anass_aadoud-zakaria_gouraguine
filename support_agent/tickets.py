"""Tickets : création après confirmation, identifiant lisible, suivi et gestion (T24).

Stockage en JSON Lines (tickets/tickets.jsonl, hors Git) : chaque ligne est l'état complet
d'un ticket ; la dernière ligne d'un identifiant fait foi (historique conservé).

Cycle de vie (T24) — le technicien fait avancer le ticket, l'employé peut le rouvrir :

    ouvert ──► en_cours ──► resolu ──► ferme
      │  ▲        │           │  ▲
      │  └────────┘           │  └── rouvrir (l'employé, 7 jours, avec une raison) ──► ouvert
      ├──────────► resolu     └──► en_cours (le technicien reprend le ticket)
      └──► ferme (doublon, pas un incident)

- passer à `resolu` ou `ferme` demande une note (ce qui a été fait, ou pourquoi on ferme) ;
- `ferme` est définitif : un problème qui revient devient un nouveau ticket ;
- chaque changement (statut, assignation, note, commentaire) entre dans `historique`, avec
  sa date et son auteur ;
- échéance de prise en charge (SLA) : 4 heures (high), 1 jour ouvré (medium), 3 jours
  ouvrés (low) après la création ; un ticket encore `ouvert` après son échéance est en retard.
"""

from __future__ import annotations

import csv
import io
import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any

from support_agent.config import TICKETS
from support_agent.escalade import delai, groupe, priorite_ticket


class Statut(StrEnum):
    OUVERT = "ouvert"
    EN_COURS = "en_cours"
    RESOLU = "resolu"
    FERME = "ferme"


TRANSITIONS: dict[Statut, frozenset[Statut]] = {
    Statut.OUVERT: frozenset({Statut.EN_COURS, Statut.RESOLU, Statut.FERME}),
    Statut.EN_COURS: frozenset({Statut.OUVERT, Statut.RESOLU, Statut.FERME}),
    Statut.RESOLU: frozenset({Statut.EN_COURS, Statut.FERME}),
    Statut.FERME: frozenset(),
}
NOTE_OBLIGATOIRE = frozenset({Statut.RESOLU, Statut.FERME})
DELAI_REOUVERTURE = timedelta(days=7)
# Échéance de prise en charge : heures calendaires (high) ou jours ouvrés (lundi à vendredi)
ECHEANCES: dict[str, tuple[str, int]] = {"high": ("heures", 4), "medium": ("jours", 1),
                                         "low": ("jours", 3)}
ACTIFS = frozenset({Statut.OUVERT, Statut.EN_COURS})
LONGUEUR_COMMENTAIRE = 1000


class ActionRefusee(ValueError):
    """Changement impossible (transition interdite, note manquante, délai dépassé...)."""


def maintenant() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _date(iso: str) -> datetime:
    d = datetime.fromisoformat(iso)
    return d if d.tzinfo else d.replace(tzinfo=UTC)


def ajouter_jours_ouvres(debut: datetime, jours: int) -> datetime:
    """`jours` jours ouvrés plus tard, à la même heure (samedi et dimanche sautés)."""
    d = debut
    while jours > 0:
        d += timedelta(days=1)
        if d.weekday() < 5:
            jours -= 1
    return d


def echeance(cree_le: str, priorite: str) -> str:
    unite, n = ECHEANCES.get(priorite, ECHEANCES["medium"])
    debut = _date(cree_le)
    fin = debut + timedelta(hours=n) if unite == "heures" else ajouter_jours_ouvres(debut, n)
    return fin.isoformat(timespec="seconds")


@dataclass
class Ticket:
    id: str
    conversation_id: str
    categorie: str
    categorie_probable: str | None
    priorite: str
    critique: bool
    groupe: str
    delai: str
    motif: str | None
    description: str
    articles_essayes: list[str]
    tentatives: int
    statut: Statut = Statut.OUVERT
    cree_le: str = field(default_factory=maintenant)
    maj_le: str = field(default_factory=maintenant)
    note: str = ""
    auteur: str = ""  # compte de l'employé (T15) ; vide pour les anciens tickets
    # --- T24 -------------------------------------------------------------------------
    assigne: str = ""  # technicien en charge ; vide = dans la file, personne dessus
    echeance: str = ""  # date limite de prise en charge (SLA)
    pris_en_charge_le: str = ""  # 1er passage hors de « ouvert »
    resolu_le: str = ""  # dernier passage à « resolu »
    historique: list[dict[str, str]] = field(default_factory=list)
    resume: str = ""  # titre court du brouillon (LLM ou règles)
    details: dict[str, Any] = field(default_factory=dict)  # faits extraits de la conversation

    def __post_init__(self) -> None:
        if not self.echeance:  # tickets créés avant T24
            self.echeance = echeance(self.cree_le, self.priorite)

    def en_dict(self) -> dict[str, Any]:
        return asdict(self)

    def en_retard(self, a: datetime | None = None) -> bool:
        """Toujours dans la file (`ouvert`) après l'échéance de prise en charge."""
        return self.statut == Statut.OUVERT and (a or datetime.now(UTC)) > _date(self.echeance)

    def sla_respecte(self) -> bool | None:
        """Pris en charge avant l'échéance ? None tant qu'il n'est pas pris en charge."""
        if not self.pris_en_charge_le:
            return None
        return _date(self.pris_en_charge_le) <= _date(self.echeance)

    def duree_resolution_h(self) -> float | None:
        if not self.resolu_le:
            return None
        return round((_date(self.resolu_le) - _date(self.cree_le)).total_seconds() / 3600, 1)

    def peut_rouvrir(self, a: datetime | None = None) -> bool:
        return (self.statut == Statut.RESOLU and bool(self.resolu_le)
                and (a or datetime.now(UTC)) <= _date(self.resolu_le) + DELAI_REOUVERTURE)


def evenement(action: str, auteur: str, texte: str = "", de: str = "", vers: str = "",
              date: str | None = None) -> dict[str, str]:
    return {"date": date or maintenant(), "auteur": auteur, "action": action, "de": de,
            "vers": vers, "texte": texte}


class Tickets:
    def __init__(self, fichier: Path | None = TICKETS / "tickets.jsonl") -> None:
        self.fichier = fichier
        self._verrou = threading.Lock()
        self._donnees: dict[str, Ticket] = {}
        if fichier is not None and fichier.exists():
            connus = set(Ticket.__dataclass_fields__)
            for ligne in fichier.read_text(encoding="utf-8").splitlines():
                if ligne.strip():
                    d = json.loads(ligne)
                    d["statut"] = Statut(d["statut"])
                    self._donnees[d["id"]] = Ticket(**{k: v for k, v in d.items() if k in connus})

    def _ecrire(self, t: Ticket) -> None:
        if self.fichier is None:
            return
        self.fichier.parent.mkdir(parents=True, exist_ok=True)
        with self.fichier.open("a", encoding="utf-8") as f:
            f.write(json.dumps(t.en_dict(), ensure_ascii=False) + "\n")

    def creer(self, brouillon: dict[str, Any]) -> Ticket:
        """Crée le ticket à partir du brouillon de la conversation (après confirmation)."""
        with self._verrou:
            existant = self.par_conversation(brouillon["conversation_id"], verrou=False)
            if existant is not None and existant.description == brouillon.get("description", ""):
                return existant  # même incident (double clic, nouvel envoi) : pas de doublon
            prio = priorite_ticket(brouillon.get("priorite"), bool(brouillon.get("critique")),
                                   brouillon.get("motif"))
            auteur = str(brouillon.get("auteur") or "")
            t = Ticket(
                id=f"INC-{len(self._donnees) + 1:05d}",
                conversation_id=brouillon["conversation_id"],
                categorie=brouillon["categorie"],
                categorie_probable=brouillon.get("categorie_probable"),
                priorite=prio,
                critique=bool(brouillon.get("critique")),
                groupe=groupe(brouillon["categorie"]),
                delai=delai(prio),
                motif=brouillon.get("motif"),
                description=brouillon.get("description", ""),
                articles_essayes=list(brouillon.get("articles_essayes", [])),
                tentatives=int(brouillon.get("tentatives", 0)),
                auteur=auteur,
                resume=str(brouillon.get("resume") or ""),
                details=dict(brouillon.get("details") or {}),
            )
            t.historique.append(evenement("creation", auteur or "employé", vers=Statut.OUVERT,
                                          date=t.cree_le))
            self._donnees[t.id] = t
            self._ecrire(t)
            return t

    def obtenir(self, ident: str) -> Ticket | None:
        return self._donnees.get(ident.strip().upper())

    def par_conversation(self, conversation_id: str, verrou: bool = True) -> Ticket | None:
        def chercher() -> Ticket | None:
            trouves = [t for t in self._donnees.values() if t.conversation_id == conversation_id]
            return trouves[-1] if trouves else None

        if not verrou:
            return chercher()
        with self._verrou:
            return chercher()

    def _modifier(self, t: Ticket, ev: dict[str, str]) -> Ticket:
        t.maj_le = ev["date"]
        t.historique.append(ev)
        self._ecrire(t)
        return t

    def changer_statut(self, ident: str, statut: Statut, note: str = "",
                       auteur: str = "") -> Ticket | None:
        """Changement de statut par un technicien (transitions de TRANSITIONS). Le même
        statut avec une note : la note est seulement mise à jour."""
        note = note.strip()
        with self._verrou:
            t = self._donnees.get(ident.strip().upper())
            if t is None:
                return None
            if statut == t.statut:
                if not note:
                    raise ActionRefusee(f"le ticket est déjà « {statut} »")
                t.note = note
                return self._modifier(t, evenement("note", auteur, note))
            if statut not in TRANSITIONS[t.statut]:
                permis = ", ".join(sorted(TRANSITIONS[t.statut])) or "aucun (définitif)"
                raise ActionRefusee(f"« {t.statut} » → « {statut} » interdit ; possible : "
                                    f"{permis}")
            if statut in NOTE_OBLIGATOIRE and not note:
                raise ActionRefusee(f"une note est obligatoire pour passer à « {statut} »")
            ev = evenement("statut", auteur, note, de=t.statut, vers=statut)
            if t.statut == Statut.OUVERT and not t.pris_en_charge_le:
                t.pris_en_charge_le = ev["date"]
            if statut == Statut.RESOLU:
                t.resolu_le = ev["date"]
            t.statut = statut
            if note:
                t.note = note
            return self._modifier(t, ev)

    def assigner(self, ident: str, technicien: str, auteur: str = "") -> Ticket | None:
        """Assigne le ticket (vide : le remet dans la file). Un ticket fermé ne bouge plus."""
        technicien = technicien.strip()
        with self._verrou:
            t = self._donnees.get(ident.strip().upper())
            if t is None:
                return None
            if t.statut == Statut.FERME:
                raise ActionRefusee("un ticket fermé ne peut plus être assigné")
            if technicien == t.assigne:
                return t
            ev = evenement("assignation", auteur, de=t.assigne, vers=technicien)
            t.assigne = technicien
            return self._modifier(t, ev)

    def commenter(self, ident: str, texte: str, auteur: str) -> Ticket | None:
        """Commentaire visible par l'employé et les techniciens (pas sur un ticket fermé)."""
        texte = " ".join(texte.split())
        if not texte:
            raise ActionRefusee("le commentaire est vide")
        if len(texte) > LONGUEUR_COMMENTAIRE:
            raise ActionRefusee(f"commentaire trop long ({LONGUEUR_COMMENTAIRE} caractères)")
        with self._verrou:
            t = self._donnees.get(ident.strip().upper())
            if t is None:
                return None
            if t.statut == Statut.FERME:
                raise ActionRefusee("ticket fermé : ouvrir un nouveau ticket")
            return self._modifier(t, evenement("commentaire", auteur, texte))

    def rouvrir(self, ident: str, raison: str, auteur: str, a: datetime | None = None
                ) -> Ticket | None:
        """L'employé rouvre un ticket résolu (7 jours au plus) : il revient dans la file
        (`ouvert`, même technicien assigné), avec la raison dans l'historique."""
        raison = " ".join(raison.split())
        if not raison:
            raise ActionRefusee("dites pourquoi le problème n'est pas résolu")
        with self._verrou:
            t = self._donnees.get(ident.strip().upper())
            if t is None:
                return None
            if not t.peut_rouvrir(a):
                raise ActionRefusee("seul un ticket résolu depuis moins de 7 jours peut être "
                                    "rouvert ; sinon, créez un nouveau ticket")
            ev = evenement("reouverture", auteur, raison[:LONGUEUR_COMMENTAIRE],
                           de=t.statut, vers=Statut.OUVERT, date=a.isoformat(timespec="seconds")
                           if a else None)
            t.statut = Statut.OUVERT
            return self._modifier(t, ev)

    def lister(self, statut: Statut | None = None, limite: int = 100, *,
               assigne: str | None = None, auteur: str | None = None,
               en_retard: bool | None = None, a: datetime | None = None) -> list[Ticket]:
        """Tickets, cas critiques puis priorité haute en tête, les plus récents d'abord.

        `assigne` : nom d'un technicien, ou "" pour les tickets que personne n'a pris ;
        `auteur` : tickets d'un employé ; `en_retard` : seulement ceux qui ont dépassé (ou
        pas) leur échéance de prise en charge.
        """
        rang = {"high": 0, "medium": 1, "low": 2}
        ts = [t for t in self._donnees.values()
              if (statut is None or t.statut == statut)
              and (assigne is None or t.assigne == assigne)
              and (auteur is None or t.auteur == auteur)
              and (en_retard is None or t.en_retard(a) == en_retard)]
        ts.sort(key=lambda t: t.cree_le, reverse=True)
        ts.sort(key=lambda t: (not t.critique, rang.get(t.priorite, 1)))
        return ts[:limite]

    def __len__(self) -> int:
        return len(self._donnees)


COLONNES_EXPORT = ["id", "cree_le", "statut", "priorite", "critique", "categorie", "groupe",
                   "assigne", "echeance", "en_retard", "pris_en_charge_le", "resolu_le",
                   "duree_resolution_h", "auteur", "resume", "description", "note"]


def exporter_csv(tickets: list[Ticket], a: datetime | None = None) -> bytes:
    """Tickets en CSV (UTF-8 avec BOM : Excel l'ouvre avec les accents) ; une cellule qui
    commence par = + - @ est préfixée d'une apostrophe (pas de formule exécutée)."""
    sortie = io.StringIO()
    w = csv.DictWriter(sortie, fieldnames=COLONNES_EXPORT, lineterminator="\n")
    w.writeheader()
    for t in tickets:
        ligne = {c: getattr(t, c, "") for c in COLONNES_EXPORT}
        ligne.update(statut=str(t.statut), en_retard=t.en_retard(a),
                     duree_resolution_h=t.duree_resolution_h() or "")
        w.writerow({k: _cellule(v) for k, v in ligne.items()})
    return ("﻿" + sortie.getvalue()).encode("utf-8")


def _cellule(v: Any) -> Any:
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v
