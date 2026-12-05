"""Secrets de Docker Compose (T22) : création, rotation et contrôle de la configuration.

    python -m support_agent.gestion_secrets creer            # secrets/jwt_secret.txt
    python -m support_agent.gestion_secrets creer --force    # rotation : nouveau secret
    python -m support_agent.gestion_secrets verifier         # contrôle avant docker compose up

Le secret n'est jamais affiché ni écrit ailleurs que dans son fichier. Compose le monte en
lecture seule dans /run/secrets/jwt_secret, et SEULEMENT dans le service `api` (l'interface
et l'entraînement n'en ont pas besoin). Ce module n'utilise que la bibliothèque standard :
il tourne avant toute installation (CI, PC sans environnement Python du projet).
"""

from __future__ import annotations

import argparse
import os
import re
import secrets
import stat
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DOSSIER = RACINE / "secrets"
JWT = "jwt_secret"
SECRET_MIN = 32  # même minimum que support_agent.securite


def chemin(dossier: Path) -> Path:
    return dossier / f"{JWT}.txt"


def creer(dossier: Path | None = None, force: bool = False) -> Path:
    """Écrit un secret aléatoire (64 caractères) ; refuse d'écraser sans `force`."""
    dossier = dossier or DOSSIER
    fichier = chemin(dossier)
    if fichier.exists() and not force:
        raise FileExistsError(f"{fichier} existe déjà (--force pour en créer un nouveau)")
    dossier.mkdir(parents=True, exist_ok=True)
    # créé directement avec les droits 600 (propriétaire seulement) : jamais lisible par
    # les autres, même un instant ; sans effet sous Windows
    descripteur = os.open(fichier, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descripteur, "w", encoding="utf-8", newline="\n") as f:
        f.write(secrets.token_urlsafe(48) + "\n")
    return fichier


def _lignes(fichier: Path) -> set[str]:
    if not fichier.is_file():
        return set()
    return {ligne.strip().rstrip("/") for ligne in fichier.read_text(encoding="utf-8").splitlines()}


def _valeur_env(fichier: Path, nom: str) -> str:
    if not fichier.is_file():
        return ""
    # [ \t] et [^\n#] : la valeur s'arrête à la fin de la ligne (et avant un commentaire)
    trouve = re.search(rf"^[ \t]*{nom}[ \t]*=[ \t]*([^\n#]*)",
                       fichier.read_text(encoding="utf-8"), re.M)
    return trouve.group(1).strip().strip("\"'") if trouve else ""


def verifier(racine: Path | None = None) -> tuple[list[str], list[str]]:
    """(problèmes bloquants, avertissements) de la configuration des secrets."""
    problemes: list[str] = []
    avertissements: list[str] = []
    racine = racine or RACINE
    fichier = chemin(racine / "secrets")
    if not fichier.is_file():
        problemes.append(f"secret absent : {fichier.relative_to(racine)} "
                         "(python -m support_agent.gestion_secrets creer)")
    else:
        valeur = fichier.read_text(encoding="utf-8").strip()
        if len(valeur) < SECRET_MIN:
            problemes.append(f"secret trop court : {SECRET_MIN} caractères au moins")
        if os.name == "posix" and fichier.stat().st_mode & stat.S_IWOTH:
            problemes.append("secret modifiable par tous les utilisateurs (chmod 600)")
    if "secrets" not in _lignes(racine / ".gitignore"):
        problemes.append(".gitignore ne contient pas « secrets/ » : le secret partirait dans Git")
    if "secrets" not in _lignes(racine / ".dockerignore"):
        problemes.append(".dockerignore ne contient pas « secrets » : le secret entrerait "
                         "dans l'image")
    if ".env" not in _lignes(racine / ".gitignore"):
        problemes.append(".gitignore ne contient pas « .env »")
    if _valeur_env(racine / ".env.example", "JWT_SECRET"):
        problemes.append(".env.example contient une valeur pour JWT_SECRET (il est versionné)")
    if _valeur_env(racine / ".env", "JWT_SECRET"):
        avertissements.append("JWT_SECRET est aussi dans .env : ignoré dans Docker (le secret "
                              "Compose passe avant), utile seulement hors Docker")
    return problemes, avertissements


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m support_agent.gestion_secrets",
                                     description=__doc__.splitlines()[0])
    commandes = parser.add_subparsers(dest="commande", required=True)
    c = commandes.add_parser("creer", help="crée secrets/jwt_secret.txt")
    c.add_argument("--force", action="store_true", help="remplace le secret existant (rotation)")
    commandes.add_parser("verifier", help="contrôle la configuration des secrets")
    args = parser.parse_args(argv)

    if args.commande == "creer":
        try:
            fichier = creer(force=args.force)
        except FileExistsError as e:
            print(e, file=sys.stderr)
            return 1
        print(f"Secret créé : {fichier.relative_to(RACINE)} (contenu non affiché)")
        if args.force:
            print("Rotation : redémarrer l'API (docker compose restart api) ; "
                  "les utilisateurs devront se reconnecter.")
        return 0

    problemes, avertissements = verifier()
    for a in avertissements:
        print(f"Avertissement : {a}")
    for p in problemes:
        print(f"Problème : {p}", file=sys.stderr)
    if problemes:
        return 1
    print("Configuration des secrets : OK")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
