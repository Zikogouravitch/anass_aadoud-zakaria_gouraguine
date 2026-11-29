"""Comptes des utilisateurs : employé ou technicien.

Les mots de passe ne sont jamais enregistrés : seulement leur empreinte scrypt (avec un sel
aléatoire), dans tickets/comptes.json (hors Git, dans le volume « tickets » sous Docker).

    python -m support_agent.comptes ajouter anass --role technicien   # demande le mot de passe
    python -m support_agent.comptes lister
    python -m support_agent.comptes supprimer anass
    python -m support_agent.comptes demo      # comptes « employe » et « technicien » de démo,
                                              # mots de passe aléatoires affichés une seule fois
"""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import json
import re
import secrets
import sys
import threading
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from support_agent.config import TICKETS, remplacer_atomiquement

FICHIER = TICKETS / "comptes.json"
LONGUEUR_MIN = 10
_NOM = re.compile(r"^[a-z0-9._-]{3,32}$")
# scrypt : coûteux en calcul et en mémoire, ce qui freine les essais en masse
N, R, P = 2**14, 8, 1


class Role(StrEnum):
    EMPLOYE = "employe"
    TECHNICIEN = "technicien"


class CompteInvalide(ValueError):
    """Nom, rôle ou mot de passe refusé ; le message est lisible tel quel."""


def hacher(mot_de_passe: str) -> str:
    sel = secrets.token_bytes(16)
    empreinte = hashlib.scrypt(mot_de_passe.encode(), salt=sel, n=N, r=R, p=P, dklen=32)
    return "$".join(["scrypt", str(N), str(R), str(P),
                     base64.b64encode(sel).decode(), base64.b64encode(empreinte).decode()])


def verifier(mot_de_passe: str, stocke: str) -> bool:
    try:
        algo, n, r, p, sel, empreinte = stocke.split("$")
        if algo != "scrypt":
            return False
        calcul = hashlib.scrypt(mot_de_passe.encode(), salt=base64.b64decode(sel), n=int(n),
                                r=int(r), p=int(p), dklen=32)
    except (ValueError, TypeError):
        return False
    return secrets.compare_digest(calcul, base64.b64decode(empreinte))


# Empreinte de référence : quand le nom est inconnu, on vérifie quand même un mot de passe,
# pour que la réponse prenne le même temps (le temps ne trahit pas les noms existants).
_EMPREINTE_LEURRE = hacher(secrets.token_urlsafe(16))


@dataclass
class Compte:
    nom: str
    role: Role
    empreinte: str
    cree_le: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))


class Comptes:
    def __init__(self, fichier: Path | None = FICHIER) -> None:
        self.fichier = fichier
        self._verrou = threading.RLock()
        self._donnees: dict[str, Compte] = {}
        self._version: int | None = None  # date de modification du fichier lu
        self._recharger()

    def _recharger(self) -> None:
        """Relit le fichier s'il a changé : un compte créé avec la commande pendant que l'API
        tourne (par exemple `docker compose exec api ...`) est accepté sans redémarrage."""
        if self.fichier is None:
            return
        with self._verrou:
            try:
                version: int | None = self.fichier.stat().st_mtime_ns
            except FileNotFoundError:
                version = None
            if version == self._version:
                return
            donnees: dict[str, Compte] = {}
            if version is not None:
                for d in json.loads(self.fichier.read_text(encoding="utf-8")):
                    donnees[d["nom"]] = Compte(d["nom"], Role(d["role"]), d["empreinte"],
                                               d["cree_le"])
            self._donnees, self._version = donnees, version

    def _ecrire(self) -> None:
        if self.fichier is None:
            return
        texte = json.dumps([asdict(c) for c in self._donnees.values()], indent=2)
        remplacer_atomiquement(self.fichier, lambda tmp: tmp.write_text(texte, encoding="utf-8"))
        self._version = self.fichier.stat().st_mtime_ns

    def ajouter(self, nom: str, role: Role | str, mot_de_passe: str) -> Compte:
        nom = nom.strip().lower()
        if not _NOM.match(nom):
            raise CompteInvalide("nom : 3 à 32 caractères parmi a-z, 0-9, « . », « _ », « - »")
        try:
            role = Role(role)
        except ValueError as e:
            raise CompteInvalide(f"rôle inconnu : {role} (employe ou technicien)") from e
        if len(mot_de_passe) < LONGUEUR_MIN:
            raise CompteInvalide(f"mot de passe : {LONGUEUR_MIN} caractères au moins")
        with self._verrou:
            self._recharger()  # ne pas écraser un compte créé ailleurs entre-temps
            if nom in self._donnees:
                raise CompteInvalide(f"le compte « {nom} » existe déjà")
            compte = Compte(nom, role, hacher(mot_de_passe))
            self._donnees[nom] = compte
            self._ecrire()
        return compte

    def supprimer(self, nom: str) -> bool:
        with self._verrou:
            self._recharger()
            present = self._donnees.pop(nom.strip().lower(), None) is not None
            if present:
                self._ecrire()
        return present

    def authentifier(self, nom: str, mot_de_passe: str) -> Compte | None:
        """Le compte si le mot de passe est bon, sinon None (même temps de réponse)."""
        self._recharger()
        compte = self._donnees.get(nom.strip().lower())
        ok = verifier(mot_de_passe, compte.empreinte if compte else _EMPREINTE_LEURRE)
        return compte if compte is not None and ok else None

    def lister(self) -> list[Compte]:
        self._recharger()
        return sorted(self._donnees.values(), key=lambda c: c.nom)

    def __len__(self) -> int:
        self._recharger()
        return len(self._donnees)


def _mot_de_passe(args: Any) -> str:
    if args.mot_de_passe_stdin:  # scripts et CI : le mot de passe arrive sur l'entrée standard
        return str(sys.stdin.readline().rstrip("\n"))
    premier = getpass.getpass("Mot de passe : ")
    if premier != getpass.getpass("Confirmation : "):
        raise CompteInvalide("les deux mots de passe sont différents")
    return premier


def main(argv: list[str] | None = None, comptes: Comptes | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sous = p.add_subparsers(dest="commande", required=True)
    aj = sous.add_parser("ajouter", help="crée un compte")
    aj.add_argument("nom")
    aj.add_argument("--role", choices=[r.value for r in Role], default=Role.EMPLOYE.value)
    aj.add_argument("--mot-de-passe-stdin", action="store_true",
                    help="lit le mot de passe sur l'entrée standard")
    sous.add_parser("lister", help="liste les comptes")
    su = sous.add_parser("supprimer", help="supprime un compte")
    su.add_argument("nom")
    sous.add_parser("demo", help="crée les comptes de démonstration")
    args = p.parse_args(argv)
    c = comptes if comptes is not None else Comptes()
    try:
        if args.commande == "ajouter":
            compte = c.ajouter(args.nom, args.role, _mot_de_passe(args))
            print(f"Compte « {compte.nom} » créé ({compte.role}).")
        elif args.commande == "lister":
            for compte in c.lister():
                print(f"{compte.nom:20} {compte.role:12} créé le {compte.cree_le}")
        elif args.commande == "supprimer":
            print("Supprimé." if c.supprimer(args.nom) else "Compte inconnu.")
        else:
            print("Comptes de démonstration (notez les mots de passe : ils ne seront plus "
                  "affichés) :")
            for nom, role in (("employe", Role.EMPLOYE), ("technicien", Role.TECHNICIEN)):
                mdp = secrets.token_urlsafe(12)
                c.ajouter(nom, role, mdp)
                print(f"  {nom:12} {mdp}")
    except CompteInvalide as e:
        raise SystemExit(f"Refusé : {e}") from e


if __name__ == "__main__":  # pragma: no cover
    main()
