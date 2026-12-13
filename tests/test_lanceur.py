"""Tests de T17 : lanceur de l'exécutable Windows et recette PyInstaller.

Critère de fin : double clic sur SupportAgent.exe, l'interface s'ouvre et répond, sans Python
installé. L'exécutable lui-même est construit et lancé par le job `exe` de la CI (Windows) ;
ici, on teste le lanceur et la recette.
"""

from __future__ import annotations

import ast
import http.server
import importlib
import json
import sys
import threading
from pathlib import Path
from typing import Any

import pytest
import uvicorn

from support_agent import config, lanceur
from support_agent.comptes import Comptes, Role
from support_agent.config import RACINE

SPEC = RACINE / "windows" / "SupportAgent.spec"


def test_dossier_livre_sources_et_gele(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    assert lanceur.dossier_livre() == RACINE  # depuis les sources
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert lanceur.dossier_livre() == tmp_path  # une fois gelé : dossier de PyInstaller


def test_config_gelee_comme_un_paquet(monkeypatch: pytest.MonkeyPatch) -> None:
    import importlib

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    try:
        c = importlib.reload(config)
        assert c.GELE and not c.DEPUIS_LES_SOURCES
        assert c.RESSOURCES == c.PAQUET / "donnees"  # même place que dans le .whl
        assert c.COMMANDE_ENTRAINEMENT == "support-agent-train"
    finally:
        monkeypatch.delattr(sys, "frozen")
        importlib.reload(config)
    assert config.DEPUIS_LES_SOURCES


def test_preparer_environnement(tmp_path: Path) -> None:
    livre, accueil = tmp_path / "livre", tmp_path / "accueil"
    (livre / "models").mkdir(parents=True)
    env = lanceur.preparer_environnement(livre, accueil)
    assert env["SUPPORT_AGENT_HOME"] == str(accueil) and "MODELS_DIR" not in env
    assert env["TICKETS_DIR"] == str(accueil / "tickets") and "HF_HOME" not in env
    assert len(env["JWT_SECRET"]) >= 32
    (livre / "models" / "support.joblib").write_bytes(b"x")
    (livre / "huggingface").mkdir()
    env2 = lanceur.preparer_environnement(livre, accueil)
    assert env2["JWT_SECRET"] == env["JWT_SECRET"]  # même secret : on reste connecté
    assert env2["MODELS_DIR"] == str(livre / "models")  # modèle livré dans l'exe
    assert env2["HF_HOME"] == str(livre / "huggingface") and env2["HF_HUB_OFFLINE"] == "1"


def test_comptes_de_demo_au_premier_lancement(tmp_path: Path) -> None:
    comptes = Comptes(tmp_path / "comptes.json")
    crees = lanceur.comptes_de_demo(tmp_path, comptes)
    assert set(crees) == {"employe", "technicien"}
    assert comptes.authentifier("employe", crees["employe"]) is not None
    compte = comptes.authentifier("technicien", crees["technicien"])
    assert compte is not None and compte.role == Role.TECHNICIEN
    texte = (tmp_path / lanceur.FICHIER_COMPTES).read_text(encoding="utf-8")
    assert crees["employe"] in texte and crees["technicien"] in texte
    assert lanceur.comptes_de_demo(tmp_path, comptes) == {}  # ensuite : rien de nouveau


def test_port_libre() -> None:
    import socket

    with socket.socket() as occupe:
        occupe.bind(("127.0.0.1", 0))
        occupe.listen()
        pris = occupe.getsockname()[1]
        autre = lanceur.port_libre(pris)
        assert autre != pris and autre > 0
    libre = lanceur.port_libre(0)
    assert libre > 0


def test_attendre_api() -> None:
    class Sante(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            corps = json.dumps({"status": "ok", "modele_charge": True}).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(corps)

        def log_message(self, *a: Any) -> None:
            pass

    serveur = http.server.HTTPServer(("127.0.0.1", 0), Sante)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{serveur.server_port}"
        assert lanceur.attendre_api(url)["modele_charge"] is True
    finally:
        serveur.shutdown()
    with pytest.raises(TimeoutError):
        lanceur.attendre_api(f"http://127.0.0.1:{lanceur.port_libre(0)}", delai=1)


def test_demarrer_api(monkeypatch: pytest.MonkeyPatch) -> None:
    import uvicorn

    vus: list[Any] = []

    class Serveur:
        def __init__(self, cfg: Any) -> None:
            vus.append(cfg)

        def run(self) -> None:
            vus.append("lancé")

    monkeypatch.setattr(uvicorn, "Server", Serveur)
    fil = lanceur.demarrer_api(8123)
    fil.join(timeout=5)
    assert vus[0].port == 8123 and vus[0].host == "127.0.0.1" and vus[1] == "lancé"
    assert fil.daemon  # s'arrête avec la fenêtre


# --- recette PyInstaller ------------------------------------------------------------------


def test_recette_pyinstaller() -> None:
    texte = SPEC.read_text(encoding="utf-8")
    ast.parse(texte)  # syntaxe Python valide
    for attendu in ('"data" / "sample"', '"data" / "eval"', '".streamlit" / "config.toml"',
                    '"support_agent/donnees/sample"', '"ui" / "app.py"', '"models"',
                    '"huggingface/hub"', 'collect_data_files("streamlit")',
                    "console=True", "SupportAgent.ico"):
        assert attendu in texte, attendu
    assert (RACINE / "windows" / "SupportAgent.ico").read_bytes()[:4] == b"\x00\x00\x01\x00"
    entree = (RACINE / "windows" / "SupportAgent.py").read_text(encoding="utf-8")
    assert "freeze_support()" in entree and "from support_agent.lanceur import main" in entree


def _modules_de_la_recette() -> list[str]:
    """Évalue l'affectation MODULES de la recette, comme PyInstaller (sans l'importer)."""
    arbre = ast.parse(SPEC.read_text(encoding="utf-8"))
    affectation = next(n for n in arbre.body if isinstance(n, ast.Assign)
                       and any(isinstance(c, ast.Name) and c.id == "MODULES" for c in n.targets))
    espace: dict[str, object] = {"RACINE": RACINE}
    hors_exe = next(n for n in arbre.body if isinstance(n, ast.Assign)
                    and any(isinstance(c, ast.Name) and c.id == "HORS_EXE" for c in n.targets))
    exec(compile(ast.Module([hors_exe, affectation], []), str(SPEC), "exec"), espace)  # noqa: S102
    return espace["MODULES"]  # type: ignore[return-value]


def test_l_exe_contient_tous_les_modules_du_projet() -> None:
    """Régression de l'exe 1.0.0 : l'interface (support_agent.ui.*) manquait, car
    collect_submodules("support_agent") ne trouve rien quand le paquet n'est pas installé
    (cas de la CI). La liste vient maintenant des fichiers, et la construction s'arrête
    si un module du projet n'est pas dans l'exe."""
    texte = SPEC.read_text(encoding="utf-8")
    assert 'collect_submodules("support_agent")' not in texte
    assert "manquants" in texte and "raise SystemExit" in texte
    modules = _modules_de_la_recette()
    attendus = {".".join(p.relative_to(RACINE).with_suffix("").parts).removesuffix(".__init__")
                for p in (RACINE / "support_agent").rglob("*.py")}
    # seul le registre MLflow (outil de la CI) reste hors de l'exe
    assert set(modules) == attendus - {"support_agent.registre"}
    for module in ("support_agent", "support_agent.ui", "support_agent.ui.composants",
                   "support_agent.ui.client", "support_agent.ui.fichier",
                   "support_agent.ui.statistiques", "support_agent.ui.style",
                   "support_agent.api.main", "support_agent.lanceur",
                   "support_agent.rag.index", "support_agent.rag.llm"):
        assert module in modules, module
    assert not any(m.endswith("__init__") for m in modules)


def test_l_exe_contient_la_boucle_et_les_protocoles_d_uvicorn() -> None:
    """Régression de l'exe 1.1.0 (avant publication) : depuis uvicorn 0.49, loops/,
    protocols/, lifespan/ et middleware/ n'ont plus de __init__.py ; collect_submodules
    ne les voyait plus et l'API s'arrêtait (« No module named 'uvicorn.loops' »)."""
    texte = SPEC.read_text(encoding="utf-8")
    assert 'collect_submodules("uvicorn")' not in texte
    arbre = ast.parse(texte)
    noms = {"DOSSIER_UVICORN", "UVICORN", "VITAUX"}
    affectations: list[ast.stmt] = [n for n in arbre.body if isinstance(n, ast.Assign)
                    and any(isinstance(c, ast.Name) and c.id in noms for c in n.targets)]
    espace: dict[str, object] = {"Path": Path, "uvicorn": uvicorn}
    exec(compile(ast.Module(affectations, []), str(SPEC), "exec"), espace)  # noqa: S102
    modules = set(espace["UVICORN"])  # type: ignore[call-overload]
    vitaux = espace["VITAUX"]
    assert isinstance(vitaux, set) and vitaux <= modules
    for module in vitaux:  # ces modules existent bien dans la version installée
        importlib.import_module(module)
    assert "uvicorn.loops.auto" in vitaux and "manquants" in texte


def test_chromadb_hors_de_l_exe() -> None:
    """T23 : ChromaDB et ses dépendances ne sont pas livrés dans l'exe (la recherche y
    répond « indisponible », le chat marche comme en 1.0.0)."""
    arbre = ast.parse(SPEC.read_text(encoding="utf-8"))
    analyse = next(n.value for n in arbre.body
                   if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call)
                   and getattr(n.value.func, "id", "") == "Analysis")
    exclus = next(k.value for k in analyse.keywords if k.arg == "excludes")
    assert "chromadb" in ast.literal_eval(exclus)


def test_l_exe_ne_livre_rien_de_prive() -> None:
    texte = SPEC.read_text(encoding="utf-8")
    for prive in ('".env"', "comptes.json", "tickets", "independant_lu"):
        assert prive not in texte, prive


def test_options_de_l_interface() -> None:
    options = lanceur.options_interface(8521, "http://127.0.0.1:8781", navigateur=False)
    assert options["server.address"] == "127.0.0.1"  # pas d'alerte du pare-feu Windows
    assert options["server.port"] == 8521 and options["server.headless"] is True
    assert options["global.developmentMode"] is False and options["logger.level"] == "warning"
    assert options["theme.base"] == "light" and options["client.toolbarMode"] == "minimal"
    assert options["client.showSidebarNavigation"] is False  # booléen, pas "false"
    # entier, pas "2" : en texte, st.chat_input et st.file_uploader plantaient dans l'exe
    assert options["server.maxUploadSize"] == 2 and type(options["server.maxUploadSize"]) is int
    # chaque option a le type que Streamlit attend (celui de sa valeur par défaut)
    from streamlit import config as config_streamlit
    for nom, valeur in options.items():
        defaut = config_streamlit._config_options_template[nom].default_val  # type: ignore[index]
        if isinstance(defaut, bool | int) and nom != "server.port":
            assert type(valeur) is type(defaut), (nom, valeur)
    assert lanceur.options_interface(1, "x", navigateur=True)["server.headless"] is False


def test_attendre_le_modele() -> None:
    reponses = iter([{"modele_charge": False}, {"modele_charge": False}, {"modele_charge": True}])

    class Sante(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps(next(reponses)).encode())

        def log_message(self, *a: Any) -> None:
            pass

    serveur = http.server.HTTPServer(("127.0.0.1", 0), Sante)
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    try:
        sante = lanceur.attendre_api(f"http://127.0.0.1:{serveur.server_port}", modele=True)
        assert sante["modele_charge"] is True  # a attendu le 3e appel
    finally:
        serveur.shutdown()


def test_journal_en_utf8() -> None:
    import io

    class Fichier(io.TextIOWrapper):
        pass

    brut = io.BytesIO()
    flux = Fichier(brut, encoding="cp1252")
    anciens = sys.stdout, sys.stderr
    sys.stdout = sys.stderr = flux
    try:
        lanceur.sortie_en_utf8()
        print("données · modèle chargé", flush=True)
    finally:
        sys.stdout, sys.stderr = anciens
    assert brut.getvalue().decode("utf-8").rstrip() == "données · modèle chargé"
