"""Commandes installées avec le paquet (T16) :

    support-agent-api      [--host 127.0.0.1] [--port 8000]   API FastAPI
    support-agent-ui       [--port 8501] [--api-url URL]      interface Streamlit (thème inclus)
    support-agent-train    [--hors-sujet 1500] [--rapide]     données puis modèle (~5 min)
    support-agent-comptes  ajouter | lister | supprimer | demo

Elles marchent depuis n'importe quel dossier : les fichiers écrits (modèle, tickets, comptes)
vont dans ~/.support_agent, ou dans SUPPORT_AGENT_HOME.
"""

from __future__ import annotations

import argparse
import os
import sys
import tomllib
from pathlib import Path
from typing import Any

from support_agent import __version__, config

APP = Path(__file__).resolve().parent / "ui" / "app.py"


def _version(p: argparse.ArgumentParser) -> None:
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")


def api(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="support-agent-api", description="Lance l'API.")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    _version(p)
    args = p.parse_args(argv)
    import uvicorn

    print(f"API : http://{args.host}:{args.port}/docs · données : {config.ACCUEIL}", flush=True)
    uvicorn.run("support_agent.api.main:app", host=args.host, port=args.port)


def reglages_streamlit(fichier: Path = config.THEME_STREAMLIT) -> dict[str, Any]:
    """Le fichier .streamlit/config.toml du projet, aplati (« theme.base » : valeur), avec les
    types du fichier (booléen, entier, texte). L'exe passe ces valeurs telles quelles à
    Streamlit : un entier lu comme texte (« 2 » pour server.maxUploadSize) cassait
    st.chat_input et st.file_uploader."""
    if not fichier.is_file():
        return {}
    options: dict[str, Any] = {}

    def aplatir(prefixe: str, valeurs: dict[str, Any]) -> None:
        for cle, valeur in valeurs.items():
            nom = f"{prefixe}.{cle}" if prefixe else cle
            if isinstance(valeur, dict):
                aplatir(nom, valeur)
            else:
                options[nom] = valeur

    aplatir("", tomllib.loads(fichier.read_text(encoding="utf-8")))
    return options


def options_streamlit(fichier: Path = config.THEME_STREAMLIT) -> list[str]:
    """Le fichier .streamlit/config.toml du projet en options de ligne de commande : Streamlit
    ne lit ce fichier que dans le dossier courant, or le paquet se lance de n'importe où."""
    return [f"--{nom}={str(valeur).lower() if isinstance(valeur, bool) else valeur}"
            for nom, valeur in reglages_streamlit(fichier).items()]


def ui(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="support-agent-ui", description="Lance l'interface.")
    p.add_argument("--port", type=int, default=8501)
    p.add_argument("--api-url", default=None, help="adresse de l'API (sinon API_URL ou :8000)")
    p.add_argument("--headless", action="store_true", help="sans ouvrir le navigateur")
    _version(p)
    args = p.parse_args(argv)
    if args.api_url:
        os.environ["API_URL"] = args.api_url
    from streamlit.web import cli as streamlit_cli

    sys.argv = ["streamlit", "run", str(APP), f"--server.port={args.port}",
                f"--server.headless={'true' if args.headless else 'false'}",
                *options_streamlit()]
    streamlit_cli.main()


def train(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="support-agent-train",
                                description="Construit les données puis entraîne le modèle.")
    p.add_argument("--hors-sujet", type=int, default=1500)
    p.add_argument("--rapide", action="store_true", help="sans mesure sur 20 %% tenus à part")
    _version(p)
    args = p.parse_args(argv)
    from support_agent import train as entrainement
    from support_agent.datasets import construire

    construire.main(["--hors-sujet", str(args.hors_sujet)])
    entrainement.main(["--rapide"] if args.rapide else [])


def comptes(argv: list[str] | None = None) -> None:
    from support_agent import comptes as module

    module.main(argv)


if __name__ == "__main__":  # pragma: no cover - python -m support_agent.cli <commande>
    commandes = {"api": api, "ui": ui, "train": train, "comptes": comptes}
    if len(sys.argv) < 2 or sys.argv[1] not in commandes:
        raise SystemExit(f"usage : python -m support_agent.cli {{{'|'.join(commandes)}}} ...")
    commandes[sys.argv[1]](sys.argv[2:])
