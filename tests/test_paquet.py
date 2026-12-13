"""Tests de T16 : paquets .whl et .tar.gz, commandes installées.

Critère de fin : `pip install support_agent-*.whl` puis `support-agent-api` répond sur
/health, hors du dossier du projet. Le test construit les deux paquets (sans isolation, ~10 s),
installe le .whl dans un dossier à part (décompressé ; dépendances déjà là) et lance
l'API depuis un autre dossier : seul le code du paquet installé est utilisé.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import tomllib
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import pytest

from support_agent import __version__, cli, config
from support_agent.config import RACINE

A_COPIER = ["pyproject.toml", "setup.py", "MANIFEST.in", "README.md", "requirements.txt",
            "requirements.lock", "support_agent", "data/sample", "data/eval", ".streamlit",
            "kb"]
COMMANDES = {"support-agent-api": "support_agent.cli:api",
             "support-agent-ui": "support_agent.cli:ui",
             "support-agent-train": "support_agent.cli:train",
             "support-agent-comptes": "support_agent.cli:comptes"}


@pytest.fixture(scope="module")
def paquets(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    """Construit le .tar.gz et le .whl à partir d'une copie propre des sources."""
    pytest.importorskip("build")
    sources = tmp_path_factory.mktemp("sources")
    for nom in A_COPIER:
        origine = RACINE / nom
        if origine.is_dir():
            shutil.copytree(origine, sources / nom,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(origine, sources / nom)
    sortie = tmp_path_factory.mktemp("dist")
    r = subprocess.run([sys.executable, "-m", "build", "--no-isolation", "--outdir", str(sortie),
                        str(sources)], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    roue = next(sortie.glob("*.whl"))
    return {"whl": roue, "sdist": next(sortie.glob("*.tar.gz"))}


def test_noms_et_version(paquets: dict[str, Path]) -> None:
    assert paquets["whl"].name == f"support_agent-{__version__}-py3-none-any.whl"  # pur Python
    assert paquets["sdist"].name == f"support_agent-{__version__}.tar.gz"
    projet = tomllib.loads((RACINE / "pyproject.toml").read_text(encoding="utf-8"))
    assert projet["project"]["dynamic"] == ["version"]  # une seule source : __init__.py
    assert projet["tool"]["setuptools"]["dynamic"]["version"]["attr"] == \
        "support_agent.__version__"
    assert projet["project"]["scripts"] == COMMANDES


def test_contenu_du_whl(paquets: dict[str, Path]) -> None:
    with zipfile.ZipFile(paquets["whl"]) as z:
        noms = set(z.namelist())
        points = z.read(f"support_agent-{__version__}.dist-info/entry_points.txt").decode()
    for fichier in ("sample/base_connaissances.csv", "sample/tobi_bueck_extrait.csv",
                    "eval/jeu_validation.csv", "eval/conversations.json",
                    "streamlit/config.toml", "kb/vpn.md"):
        assert f"support_agent/donnees/{fichier}" in noms, fichier
    assert "support_agent/rag/ingestion.py" in noms  # T23
    assert "support_agent/ui/app.py" in noms and "support_agent/cli.py" in noms
    assert not any(n.startswith(("tests/", "docs/", "models/", "data/")) for n in noms)
    assert not any(n.endswith((".joblib", ".env", "comptes.json")) for n in noms)  # rien de privé
    for commande, cible in COMMANDES.items():
        assert f"{commande} = {cible}" in points
    # mêmes octets que les fichiers du dépôt (base de connaissances non modifiée)
    with zipfile.ZipFile(paquets["whl"]) as z:
        assert z.read("support_agent/donnees/sample/base_connaissances.csv") == \
            (RACINE / "data" / "sample" / "base_connaissances.csv").read_bytes()


def test_contenu_du_tar_gz(paquets: dict[str, Path]) -> None:
    with tarfile.open(paquets["sdist"]) as t:
        noms = {n.split("/", 1)[1] for n in t.getnames() if "/" in n}
    for fichier in ("pyproject.toml", "setup.py", "MANIFEST.in", "README.md",
                    "data/sample/base_connaissances.csv", "data/eval/jeu_independant.csv",
                    ".streamlit/config.toml", "support_agent/cli.py", "kb/vpn.md"):
        assert fichier in noms, fichier  # de quoi reconstruire le .whl
    assert not any(n.startswith(("tests/", "docs/", "models/")) for n in noms)


def _port_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_installe_hors_du_projet_l_api_repond(paquets: dict[str, Path], tmp_path: Path) -> None:
    """Critère de fin de T16, avec le vrai paquet installé dans un dossier à part."""
    site = tmp_path / "lib" / "site-packages"  # comme un environnement Python
    # un .whl pur Python s'installe en le décompressant (c'est ce que fait pip) ; les
    # dépendances sont déjà celles de l'environnement des tests
    with zipfile.ZipFile(paquets["whl"]) as z:
        z.extractall(site)
    ailleurs, accueil = tmp_path / "ailleurs", tmp_path / "accueil"
    ailleurs.mkdir()
    env = {k: v for k, v in os.environ.items()
           if k not in {"DATA_DIR", "MODELS_DIR", "TICKETS_DIR", "PYTHONPATH"}}
    env |= {"PYTHONPATH": str(site), "SUPPORT_AGENT_HOME": str(accueil),
            "JWT_SECRET": "s" * 40, "PYTHONIOENCODING": "utf-8"}

    # 1. la configuration du paquet installé : ressources DANS le paquet, écritures à part
    code = ("import json, support_agent, support_agent.config as c; print(json.dumps({"
            "'fichier': support_agent.__file__, 'sources': c.DEPUIS_LES_SOURCES, "
            "'sample': str(c.SAMPLE), 'eval': str(c.EVAL), 'modeles': str(c.MODELS), "
            "'theme': str(c.THEME_STREAMLIT), 'commande': c.COMMANDE_ENTRAINEMENT}))")
    r = subprocess.run([sys.executable, "-c", code], cwd=ailleurs, env=env, capture_output=True,
                       text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-2000:]
    infos: dict[str, Any] = json.loads(r.stdout)
    assert Path(infos["fichier"]).is_relative_to(site)  # pas le code du dépôt
    assert infos["sources"] is False and infos["commande"] == "support-agent-train"
    assert Path(infos["sample"]) == site / "support_agent" / "donnees" / "sample"
    assert Path(infos["eval"]) == site / "support_agent" / "donnees" / "eval"
    assert Path(infos["theme"]).is_file() and Path(infos["modeles"]) == accueil / "models"

    # 2. la commande de comptes, puis l'API, lancées depuis un autre dossier
    r = subprocess.run([sys.executable, "-m", "support_agent.cli", "comptes", "demo"],
                       cwd=ailleurs, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "technicien" in r.stdout, r.stderr[-2000:]
    assert (accueil / "tickets" / "comptes.json").is_file()  # écrit hors du projet
    port = _port_libre()
    api = subprocess.Popen([sys.executable, "-m", "support_agent.cli", "api", "--port", str(port)],
                           cwd=ailleurs, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        sante: dict[str, Any] = {}
        for _ in range(120):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as rep:
                    sante = json.loads(rep.read())
                break
            except OSError:
                time.sleep(0.5)
        # llm : False (OLLAMA_ACTIVE=false hérité de conftest), ou None si /health répond
        # avant la fin de la décision, faite en arrière-plan au démarrage
        assert sante.pop("llm", "absent") in (False, None)
        assert sante == {"status": "ok", "modele_charge": False, "version": __version__}
    finally:
        api.terminate()
        api.wait(timeout=30)


# --- commandes (sans lancer les serveurs) --------------------------------------------------


def test_commande_api(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    import uvicorn

    appels: list[tuple[Any, ...]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **kw: appels.append((a, kw)))
    cli.api(["--port", "9001", "--host", "0.0.0.0"])
    assert appels == [(("support_agent.api.main:app",), {"host": "0.0.0.0", "port": 9001})]
    assert "http://0.0.0.0:9001/docs" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.api(["--version"])
    assert __version__ in capsys.readouterr().out


def test_commande_ui_avec_le_theme(monkeypatch: pytest.MonkeyPatch) -> None:
    from streamlit.web import cli as streamlit_cli

    vus: list[list[str]] = []
    monkeypatch.setattr(streamlit_cli, "main", lambda: vus.append(list(sys.argv)))
    monkeypatch.delenv("API_URL", raising=False)
    cli.ui(["--port", "8600", "--api-url", "http://api:8000", "--headless"])
    argv = vus[0]
    assert argv[:3] == ["streamlit", "run", str(cli.APP)] and Path(argv[2]).is_file()
    assert "--server.port=8600" in argv and "--server.headless=true" in argv
    assert "--theme.base=light" in argv and "--client.toolbarMode=minimal" in argv
    assert "--client.showSidebarNavigation=false" in argv  # booléens en minuscules
    assert os.environ["API_URL"] == "http://api:8000"
    monkeypatch.delenv("API_URL")


def test_options_streamlit(tmp_path: Path) -> None:
    f = tmp_path / "config.toml"
    f.write_text('[theme]\nbase = "dark"\n[theme.sidebar]\nshowBorder = true\n[server]\n'
                 "port = 1\n", encoding="utf-8")
    assert cli.options_streamlit(f) == ["--theme.base=dark", "--theme.sidebar.showBorder=true",
                                        "--server.port=1"]
    assert cli.options_streamlit(tmp_path / "absent.toml") == []
    assert config.THEME_STREAMLIT == RACINE / ".streamlit" / "config.toml"  # depuis les sources


def test_commande_train(monkeypatch: pytest.MonkeyPatch) -> None:
    from support_agent import train
    from support_agent.datasets import construire

    appels: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(construire, "main", lambda argv: appels.append(("construire", argv)))
    monkeypatch.setattr(train, "main", lambda argv: appels.append(("train", argv)))
    cli.train(["--hors-sujet", "10", "--rapide"])
    assert appels == [("construire", ["--hors-sujet", "10"]), ("train", ["--rapide"])]
    appels.clear()
    cli.train([])
    assert appels == [("construire", ["--hors-sujet", "1500"]), ("train", [])]


def test_commande_comptes(monkeypatch: pytest.MonkeyPatch) -> None:
    from support_agent import comptes

    vus: list[Any] = []
    monkeypatch.setattr(comptes, "main", lambda argv: vus.append(argv))
    cli.comptes(["lister"])
    assert vus == [["lister"]]


def test_depuis_les_sources() -> None:
    assert config.DEPUIS_LES_SOURCES and config.RESSOURCES == RACINE / "data"
    assert "python -m support_agent.train" in config.COMMANDE_ENTRAINEMENT
    for source in ("data/sample", "data/eval", ".streamlit"):  # ce que setup.py copie
        assert (RACINE / source).is_dir(), source


def test_image_docker_reste_en_mode_sources() -> None:
    """Dans l'image, /app n'a pas de pyproject.toml : c'est l'emplacement qui compte."""
    assert config.DEPUIS_LES_SOURCES  # le dépôt n'est pas dans site-packages
    texte = (RACINE / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY support_agent ./support_agent" in texte and "pip install ." not in texte
