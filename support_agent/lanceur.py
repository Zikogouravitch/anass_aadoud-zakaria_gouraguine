"""Lanceur de l'application de bureau (T17) : un double clic sur SupportAgent.exe suffit.

1. prépare le dossier de l'utilisateur (~/.support_agent, ou SUPPORT_AGENT_HOME) : secret
   des jetons, comptes de démonstration au 1er lancement (mots de passe dans un fichier) ;
2. démarre l'API (thread) avec le modèle et MiniLM livrés dans l'exécutable, sans internet ;
3. démarre l'interface Streamlit avec le thème du projet et ouvre le navigateur.

La fenêtre de console reste ouverte : elle affiche les adresses et, au 1er lancement, les
comptes. La fermer arrête l'application. Le même lanceur marche depuis les sources :
`python -m support_agent.lanceur --sans-navigateur`.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

FICHIER_COMPTES = "comptes_demo.txt"


def dossier_livre() -> Path:
    """Racine des fichiers livrés : celle de PyInstaller une fois gelé, sinon le dépôt."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def port_libre(prefere: int) -> int:
    """Le port préféré s'il est libre, sinon un port libre choisi par le système."""
    for port in (prefere, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
            except OSError:
                continue
            return int(s.getsockname()[1])
    raise OSError("aucun port libre")  # pragma: no cover


def preparer_environnement(livre: Path, accueil: Path) -> dict[str, str]:
    """Variables à poser AVANT d'importer la configuration de l'application."""
    accueil.mkdir(parents=True, exist_ok=True)
    secret = accueil / "jwt_secret"
    if not secret.exists():  # même secret d'un lancement à l'autre : on reste connecté
        secret.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    env = {"SUPPORT_AGENT_HOME": str(accueil), "JWT_SECRET": secret.read_text().strip(),
           "TICKETS_DIR": str(accueil / "tickets")}
    if (livre / "models" / "support.joblib").is_file():  # modèle livré (lecture seule)
        env["MODELS_DIR"] = str(livre / "models")
    if (livre / "huggingface").is_dir():  # MiniLM livré : aucun téléchargement
        env |= {"HF_HOME": str(livre / "huggingface"), "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1"}
    return env


def comptes_de_demo(accueil: Path, comptes: Any = None) -> dict[str, str]:
    """Au 1er lancement (aucun compte), crée employe / technicien ; mots de passe gardés
    dans un fichier de l'utilisateur pour pouvoir se connecter. Ensuite : rien."""
    from support_agent.comptes import Comptes, Role  # après preparer_environnement

    comptes = comptes if comptes is not None else Comptes()
    if len(comptes):
        return {}
    crees = {}
    for nom, role in (("employe", Role.EMPLOYE), ("technicien", Role.TECHNICIEN)):
        crees[nom] = secrets.token_urlsafe(9)
        comptes.ajouter(nom, role, crees[nom])
    lignes = [f"{nom:<12} {mdp}" for nom, mdp in crees.items()]
    (accueil / FICHIER_COMPTES).write_text(
        "Comptes de démonstration (créés au 1er lancement)\n\n" + "\n".join(lignes) + "\n",
        encoding="utf-8")
    return crees


def demarrer_api(port: int) -> threading.Thread:
    import uvicorn

    from support_agent.api.main import app

    serveur = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port,
                                            log_level="warning"))
    fil = threading.Thread(target=serveur.run, name="api", daemon=True)
    fil.start()
    return fil


def attendre_api(url: str, delai: float = 180.0, modele: bool = False) -> dict[str, Any]:
    """Attend que l'API réponde ; avec `modele`, attend aussi que le modèle soit chargé."""
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=2) as rep:
                sante: dict[str, Any] = json.loads(rep.read())
            if sante.get("modele_charge") or not modele:
                return sante
        except OSError:
            pass
        time.sleep(0.5)
    raise TimeoutError(f"l'API ne répond pas sur {url}")


def options_interface(port: int, url_api: str, navigateur: bool) -> dict[str, Any]:
    """Réglages Streamlit de l'exe : thème du projet, port choisi, mode production, et
    écoute sur 127.0.0.1 seulement (pas d'alerte du pare-feu Windows, rien d'exposé au réseau)."""
    from support_agent.cli import options_streamlit

    options: dict[str, Any] = {}
    for option in options_streamlit():
        cle, valeur = option.removeprefix("--").split("=", 1)
        options[cle] = {"true": True, "false": False}.get(valeur, valeur)
    return options | {
        "server.port": port, "server.address": "127.0.0.1", "browser.serverAddress": "localhost",
        "server.headless": not navigateur, "server.fileWatcherType": "none",
        "server.runOnSave": False, "global.developmentMode": False,
        "browser.gatherUsageStats": False, "logger.level": "warning",
    }


def demarrer_interface(port: int, url_api: str, navigateur: bool) -> None:  # pragma: no cover
    """Streamlit dans le thread principal (il en a besoin pour ses signaux)."""
    from streamlit.web import bootstrap

    from support_agent.cli import APP

    os.environ["API_URL"] = url_api
    options = options_interface(port, url_api, navigateur)
    bootstrap.load_config_options(flag_options=options)  # sinon les options sont ignorées
    bootstrap.run(str(APP), False, [], options)


def sortie_en_utf8() -> None:
    """Journal redirigé vers un fichier (CI, raccourci) : UTF-8 au lieu de cp1252, sinon les
    accents deviennent illisibles. Dans une vraie console, Windows affiche déjà l'Unicode."""
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure") and not flux.isatty():
            flux.reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> None:  # pragma: no cover - testé en vrai (exe)
    p = argparse.ArgumentParser(prog="SupportAgent", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--sans-navigateur", action="store_true", help="n'ouvre pas le navigateur")
    p.add_argument("--port-api", type=int, default=8000)
    p.add_argument("--port-ui", type=int, default=8501)
    args = p.parse_args(argv)
    sortie_en_utf8()

    livre = dossier_livre()
    accueil = Path(os.environ.get("SUPPORT_AGENT_HOME") or Path.home() / ".support_agent")
    os.environ.update(preparer_environnement(livre, accueil))

    from support_agent import __version__

    port_api, port_ui = port_libre(args.port_api), port_libre(args.port_ui)
    url_api = f"http://127.0.0.1:{port_api}"
    print(f"Support Desk {__version__} · données : {accueil}")
    crees = comptes_de_demo(accueil)
    print("Démarrage de l'API et chargement du modèle (environ 30 s)...", flush=True)
    demarrer_api(port_api)
    sante = attendre_api(url_api, modele="MODELS_DIR" in os.environ)
    print(f"API : {url_api}/docs · modèle chargé : {'oui' if sante['modele_charge'] else 'non'}")
    print(f"Interface : http://localhost:{port_ui}")
    if crees:
        print("\n1er lancement : comptes de démonstration (aussi dans "
              f"{accueil / FICHIER_COMPTES})")
        for nom, mdp in crees.items():
            print(f"   {nom:<12} {mdp}")
    print("\nFermez cette fenêtre pour arrêter l'application.\n", flush=True)
    demarrer_interface(port_ui, url_api, navigateur=not args.sans_navigateur)


if __name__ == "__main__":  # pragma: no cover
    main()
