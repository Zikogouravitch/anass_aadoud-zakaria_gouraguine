"""Tests de T10 : fichiers Docker, dossiers configurables, dépendances déclarées.

Le lancement réel (`docker compose up`, `/health`, port 8501) est vérifié à la main et,
à partir de T11, par la CI.
"""

from __future__ import annotations

import importlib
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml

from support_agent import config

RACINE = config.RACINE


def _lire(nom: str) -> str:
    return (RACINE / nom).read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    donnees: dict[str, Any] = yaml.safe_load(_lire("docker-compose.yml"))
    return donnees


# --- dossiers configurables --------------------------------------------------------


def test_dossier_par_defaut_et_variable(monkeypatch: pytest.MonkeyPatch,
                                        tmp_path: Path) -> None:
    monkeypatch.delenv("X_TEST_DIR", raising=False)
    assert config.dossier("X_TEST_DIR", tmp_path / "defaut") == tmp_path / "defaut"
    monkeypatch.setenv("X_TEST_DIR", "   ")  # vide : défaut
    assert config.dossier("X_TEST_DIR", tmp_path / "defaut") == tmp_path / "defaut"
    monkeypatch.setenv("X_TEST_DIR", str(tmp_path / "ailleurs"))
    assert config.dossier("X_TEST_DIR", tmp_path / "defaut") == (tmp_path / "ailleurs").resolve()


def test_config_suit_les_variables(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for nom in ("DATA_DIR", "MODELS_DIR", "TICKETS_DIR"):
        monkeypatch.setenv(nom, str(tmp_path / nom.lower()))
    for sous in ("sample", "eval"):  # comme dans l'image Docker : fichiers copiés dans DATA_DIR
        (tmp_path / "data_dir" / sous).mkdir(parents=True)
    try:
        c = importlib.reload(config)
        assert (tmp_path / "data_dir").resolve() == c.DATA
        assert c.SAMPLE == c.DATA / "sample" and c.EVAL == c.DATA / "eval"
        assert (tmp_path / "models_dir").resolve() == c.MODELS
        assert (tmp_path / "tickets_dir").resolve() == c.TICKETS
    finally:
        for nom in ("DATA_DIR", "MODELS_DIR", "TICKETS_DIR"):
            monkeypatch.delenv(nom)
        importlib.reload(config)
    assert config.MODELS == RACINE / "models"  # sans variable : dossiers du projet


# --- Dockerfile ----------------------------------------------------------------------


def _etapes(d: str) -> dict[str, str]:
    """Texte de chaque étape du Dockerfile, par nom (FROM ... AS nom)."""
    morceaux = re.split(r"^FROM .* AS (\w+)$", d, flags=re.M)
    return dict(zip(morceaux[1::2], morceaux[2::2], strict=True))


def test_dockerfile() -> None:
    d = _lire("Dockerfile")
    bases = re.findall(r"^FROM (\S+) AS", d, re.M)
    assert bases == ["python:3.11-slim-bookworm"] * 2  # même base, version exacte
    assert "|| true" not in d  # aucune erreur masquée (hadolint SC2015)
    assert "pip install -r requirements.lock" in d  # versions exactes, torch CPU
    assert "SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2'" in d
    assert "HF_HUB_OFFLINE=1" in d  # démarrage sans internet
    assert re.search(r"^USER agent$", d, re.M)  # pas de root
    assert not re.search(r"^COPY \. ", d, re.M)  # copie ciblée : jamais .env ni .venv
    for source in re.findall(r"^COPY (?!--from)(\S+) ", d, re.M):
        assert (RACINE / source).exists(), f"COPY {source} : introuvable"


def test_construction_en_deux_etapes() -> None:
    """T21 : builder installe et télécharge ; runtime ne reçoit que le résultat."""
    d = _lire("Dockerfile")
    etapes = _etapes(d)
    assert list(etapes) == ["builder", "runtime"]  # la dernière étape est l'image finale
    builder, runtime = etapes["builder"], etapes["runtime"]
    assert "pip install -r requirements.lock" in builder
    assert "--mount=type=cache,target=/root/.cache/pip" in builder  # cache hors de l'image
    assert "SentenceTransformer(" in builder
    assert "pip install" not in runtime  # rien n'est installé dans l'image finale
    assert "COPY --from=builder /opt/venv /opt/venv" in runtime
    assert "COPY --from=builder /opt/huggingface /opt/huggingface" in runtime
    assert d.startswith("# syntax=docker/dockerfile:1")  # BuildKit (cache de pip)


def test_ordre_des_couches() -> None:
    """Ce qui change le moins d'abord : modifier le code ne recopie pas les dépendances."""
    runtime = _etapes(_lire("Dockerfile"))["runtime"]
    ordre = ["COPY --from=builder /opt/venv", "COPY --from=builder /opt/huggingface",
             "COPY data/sample", "COPY support_agent", "USER agent", "CMD "]
    positions = [runtime.index(x) for x in ordre]
    assert positions == sorted(positions)
    # le nettoyage est dans la même instruction que ce qu'il nettoie (sinon les fichiers
    # supprimés resteraient dans une couche précédente)
    builder = _etapes(_lire("Dockerfile"))["builder"]
    nettoyage = next(i for i in builder.split("\nRUN ") if "torch/include" in i)
    assert "pip uninstall -y -q pip" in nettoyage and "-name tests" in nettoyage


def test_dockerignore() -> None:
    lignes = set(_lire(".dockerignore").split())
    assert {".env", ".venv", ".git", "data/raw", "data/processed", "models", "tickets"} <= lignes
    # T21 : contexte de construction réduit à ce que l'image utilise
    assert {"windows", "setup.py", "MANIFEST.in", "requirements-dev.txt",
            "requirements-dev.lock", "dist", "build"} <= lignes


def test_lock_sans_cuda() -> None:
    lock = _lire("requirements.lock")
    assert re.search(r"^torch==\S+\+cpu", lock, re.M)
    assert "nvidia-" not in lock


# --- docker-compose.yml ----------------------------------------------------------------


def test_services_et_ports(compose: dict[str, Any]) -> None:
    s = compose["services"]
    assert set(s) == {"api", "ui", "train", "chroma", "index", "ollama", "ollama-modele",
                      "mlflow"}
    assert s["api"]["ports"] == ["${API_PORT:-8000}:8000"]  # 8000 par défaut, réglable
    assert s["ui"]["ports"] == ["${UI_PORT:-8501}:8501"]
    assert s["ui"]["environment"]["API_URL"] == "http://api:8000"
    assert s["ui"]["depends_on"]["api"]["condition"] == "service_healthy"
    for nom in ("api", "ui"):
        assert s[nom]["healthcheck"]["test"][0] == "CMD"
        assert s[nom]["restart"] == "unless-stopped"
    assert "/health" in " ".join(s["api"]["healthcheck"]["test"])
    assert "_stcore/health" in " ".join(s["ui"]["healthcheck"]["test"])


def test_volumes_et_chemins(compose: dict[str, Any]) -> None:
    s = compose["services"]
    assert {"models:/app/models", "tickets:/app/tickets"} <= set(s["api"]["volumes"])
    assert "models:/app/models" in s["train"]["volumes"]
    assert set(compose["volumes"]) == {"models", "tickets", "donnees-brutes",
                                       "donnees-construites", "chroma", "ollama"}
    for nom in ("api", "train"):  # les chemins d'un .env de PC ne passent pas
        env = s[nom]["environment"]
        assert env["MODELS_DIR"] == "/app/models" and env["TICKETS_DIR"] == "/app/tickets"


def test_entrainement_a_la_demande(compose: dict[str, Any]) -> None:
    train = compose["services"]["train"]
    assert train["profiles"] == ["train"]
    assert "support_agent.datasets.construire" in train["command"][-1]
    assert "support_agent.train" in train["command"][-1]


def test_env_et_secret_seulement_dans_l_api(compose: dict[str, Any]) -> None:
    """T22 : chaque service ne reçoit que ce dont il a besoin."""
    s = compose["services"]
    assert s["api"]["env_file"] == [{"path": ".env", "required": False}]
    assert s["api"]["secrets"] == ["jwt_secret"]
    for nom in set(s) - {"api"}:  # ni .env (qui peut contenir des secrets) ni secret
        assert "env_file" not in s[nom] and "secrets" not in s[nom]
    assert compose["secrets"] == {"jwt_secret": {"file": "./secrets/jwt_secret.txt"}}
    for service in s.values():  # jamais de secret en clair dans le fichier
        assert "JWT_SECRET" not in (service.get("environment") or {})


def test_conteneurs_durcis(compose: dict[str, Any]) -> None:
    """T22 : lecture seule, aucune capacité, pas d'élévation de privilèges."""
    s = compose["services"]
    for nom in ("api", "ui"):
        assert s[nom]["read_only"] is True
        assert s[nom]["tmpfs"] == ["/tmp"]
        assert s[nom]["pids_limit"] == 512
    for nom in ("api", "ui", "train"):  # train écrit ses téléchargements : pas en lecture seule
        assert s[nom]["cap_drop"] == ["ALL"]
        assert s[nom]["security_opt"] == ["no-new-privileges:true"]
        assert "privileged" not in s[nom] and "cap_add" not in s[nom]
        assert "user" not in s[nom]  # l'utilisateur sans droits root vient de l'image


def test_secrets_hors_git_et_hors_image() -> None:
    assert "secrets/" in _lire(".gitignore").split()
    assert "secrets" in _lire(".dockerignore").split()


# --- dépendances et fins de ligne ---------------------------------------------------------


def _noms(lignes: list[str]) -> set[str]:
    return {re.split(r"[<>=\[ ]", ligne.strip())[0].lower() for ligne in lignes
            if ligne.strip() and not ligne.strip().startswith(("#", "-"))}


def test_pyproject_declare_les_dependances() -> None:
    projet = tomllib.loads(_lire("pyproject.toml"))["project"]
    attendues = _noms(_lire("requirements.txt").splitlines())
    assert _noms(projet["dependencies"]) == attendues


def test_gitattributes() -> None:
    g = _lire(".gitattributes")
    assert "* text=auto eol=lf" in g and "*.joblib binary" in g


# --- enregistrement atomique (modèle et mesures) -------------------------------------


def test_remplacer_atomiquement(tmp_path: Path) -> None:
    cible = tmp_path / "models" / "m.bin"
    config.remplacer_atomiquement(cible, lambda tmp: tmp.write_text("v1", encoding="utf-8"))
    config.remplacer_atomiquement(cible, lambda tmp: tmp.write_text("v2", encoding="utf-8"))
    assert cible.read_text(encoding="utf-8") == "v2"
    assert [p.name for p in cible.parent.iterdir()] == ["m.bin"]  # aucun fichier temporaire


def test_echec_garde_l_ancien_fichier(tmp_path: Path) -> None:
    cible = tmp_path / "m.bin"
    cible.write_text("ancien", encoding="utf-8")

    def ecriture_ratee(tmp: Path) -> None:
        tmp.write_text("à moitié", encoding="utf-8")
        raise OSError("disque plein")

    with pytest.raises(OSError, match="disque plein"):
        config.remplacer_atomiquement(cible, ecriture_ratee)
    assert cible.read_text(encoding="utf-8") == "ancien"
    assert [p.name for p in tmp_path.iterdir()] == ["m.bin"]


# --- T23 : HEALTHCHECK, réseaux, journaux, bind mounts, profils rag / llm / mlflow ----------


def test_healthcheck_dans_l_image() -> None:
    runtime = _etapes(_lire("Dockerfile"))["runtime"]
    ligne = re.search(r"^HEALTHCHECK (.*?)\n(?!\s)", runtime, re.M | re.S)
    assert ligne is not None
    assert "--start-period=60s" in ligne.group(1) and "localhost:8000/health" in ligne.group(1)
    assert runtime.index("HEALTHCHECK") < runtime.index("CMD [")
    assert "COPY kb ./kb" in runtime  # guides livrés dans l'image (bind mount avec Compose)


def test_services_ponctuels_sans_controle_de_sante(compose: dict[str, Any]) -> None:
    """L'image déclare la santé de l'API : les tâches qui ne servent rien la désactivent."""
    s = compose["services"]
    for nom in ("train", "index"):
        assert s[nom]["healthcheck"] == {"disable": True}
    for nom in ("api", "ui", "chroma", "ollama", "mlflow"):
        assert s[nom]["healthcheck"]["test"][0] in {"CMD", "CMD-SHELL"}


def test_reseaux_front_et_back(compose: dict[str, Any]) -> None:
    s = compose["services"]
    assert set(compose["networks"]) == {"front", "back"}
    assert s["api"]["networks"] == ["front", "back"]  # seul pont entre les deux
    assert s["ui"]["networks"] == ["front"]  # l'interface ne voit que l'API
    for nom in ("chroma", "ollama", "ollama-modele", "index", "train"):
        assert s[nom]["networks"] == ["back"], nom
        assert "ports" not in s[nom], nom  # services internes : aucun port publié
    assert s["mlflow"]["networks"] == ["front"]
    assert s["mlflow"]["ports"] == ["127.0.0.1:${MLFLOW_PORT:-5000}:5000"]  # ce PC seulement
    env = s["api"]["environment"]  # l'API joint les services par leur nom
    assert env["CHROMA_URL"] == "http://chroma:8000"
    assert env["OLLAMA_URL"] == "http://ollama:11434"


def test_journaux_avec_rotation(compose: dict[str, Any]) -> None:
    for nom, service in compose["services"].items():
        assert service["logging"] == {"driver": "json-file",
                                      "options": {"max-size": "10m", "max-file": "3"}}, nom


def test_profils(compose: dict[str, Any]) -> None:
    """Par défaut : api et ui seulement (CI, démo) ; le reste se lance à la demande."""
    s = compose["services"]
    assert {n for n, v in s.items() if "profiles" not in v} == {"api", "ui"}
    assert s["chroma"]["profiles"] == s["index"]["profiles"] == ["rag"]
    assert s["ollama"]["profiles"] == s["ollama-modele"]["profiles"] == ["llm"]
    assert s["mlflow"]["profiles"] == ["mlflow"]


def test_bind_mounts_et_volumes_nommes(compose: dict[str, Any]) -> None:
    s = compose["services"]
    assert "./kb:/app/kb:ro" in s["index"]["volumes"]  # guides du PC, en lecture seule
    assert ".:/projet" in s["mlflow"]["volumes"]  # mlflow.db du projet
    assert "chroma:/data" in s["chroma"]["volumes"]
    assert "ollama:/root/.ollama" in s["ollama"]["volumes"]
    assert s["index"]["depends_on"]["chroma"]["condition"] == "service_healthy"
    assert s["ollama-modele"]["depends_on"]["ollama"]["condition"] == "service_healthy"
    assert s["index"]["environment"]["CHROMA_URL"] == "http://chroma:8000"


def test_images_externes_epinglees(compose: dict[str, Any]) -> None:
    """Images publiques avec une version exacte, la même que les clients Python."""
    s = compose["services"]
    lock = _lire("requirements.lock") + _lire("requirements-dev.lock")
    chroma = s["chroma"]["image"].split(":")[1]
    assert re.search(rf"^chromadb=={re.escape(chroma)}$", lock, re.M)
    mlflow = s["mlflow"]["image"].split(":v")[1]
    assert re.search(rf"^mlflow=={re.escape(mlflow)}$", lock, re.M)
    assert s["ollama"]["image"] == s["ollama-modele"]["image"]
    for service in s.values():
        image = service.get("image", "")
        assert not image.endswith(":latest") or image == "agent-support-info:latest"


def test_services_t23_durcis(compose: dict[str, Any]) -> None:
    s = compose["services"]
    for nom in ("chroma", "index"):
        assert s[nom]["read_only"] is True and s[nom]["cap_drop"] == ["ALL"], nom
    for nom in ("chroma", "index", "ollama", "ollama-modele", "mlflow"):
        assert s[nom]["security_opt"] == ["no-new-privileges:true"], nom
        assert "privileged" not in s[nom] and "cap_add" not in s[nom], nom
