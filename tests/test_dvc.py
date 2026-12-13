"""Tests de T19 : DVC (données versionnées, remote, pipeline, paramètres, reproductibilité).

Critère de fin : après `git clone`, `dvc pull` redonne les mêmes données et le même modèle ;
`dvc repro` refait le modèle à l'identique ; `dvc exp run -S ...` compare des hyperparamètres.
"""

from __future__ import annotations

import configparser
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from support_agent import parametres
from support_agent.config import RACINE
from support_agent.modele import Hyper

DVC_YAML = yaml.safe_load((RACINE / "dvc.yaml").read_text(encoding="utf-8"))
PARAMS = yaml.safe_load((RACINE / "params.yaml").read_text(encoding="utf-8"))
ETAPES = ["donnees", "entrainement", "validation", "bilan", "index",  # index : T23
          "eval_rag", "securite",  # T26
          "registre"]  # registre : T20


def _chemins(liste: list[Any]) -> list[str]:
    """Chemins d'une liste deps / outs / metrics (une entrée peut être {chemin: options})."""
    return [next(iter(x)) if isinstance(x, dict) else str(x) for x in liste]


# --- paramètres ------------------------------------------------------------------------


def test_params_egaux_aux_valeurs_par_defaut() -> None:
    """Sans params.yaml (paquet, exe, Docker), le modèle est le même qu'avec."""
    assert PARAMS["modele"] == Hyper().__dict__
    assert PARAMS["donnees"]["hors_sujet"] == 1500


def test_lecture_des_parametres(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SEUIL_ABSTENTION", raising=False)
    monkeypatch.setattr(parametres, "seuil_impose", lambda: None)
    f = tmp_path / "params.yaml"
    f.write_text("modele:\n  C: 0.5\n  seuil: 0.4\n  inconnu: 3\n", encoding="utf-8")
    h = parametres.hyper(f)
    assert (h.C, h.seuil, h.min_df) == (0.5, 0.4, 2)  # clé inconnue ignorée
    assert parametres.seuil(0.9, f) == 0.4
    assert parametres.seuil(0.9, tmp_path / "absent.yaml") == 0.9  # valeur du modèle
    assert parametres.hyper(tmp_path / "absent.yaml") == Hyper()
    (tmp_path / "vide.yaml").write_text("", encoding="utf-8")
    assert parametres.lire(tmp_path / "vide.yaml") == {}
    (tmp_path / "liste.yaml").write_text("- 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="dictionnaire"):
        parametres.lire(tmp_path / "liste.yaml")


def test_seuil_impose_par_l_environnement(tmp_path: Path,
                                          monkeypatch: pytest.MonkeyPatch) -> None:
    f = tmp_path / "params.yaml"
    f.write_text("modele:\n  seuil: 0.4\n", encoding="utf-8")
    monkeypatch.setenv("SEUIL_ABSTENTION", "0.7")
    assert parametres.seuil_impose() == 0.7
    assert parametres.seuil(0.9, f) == 0.7 and parametres.hyper(f).seuil == 0.7
    monkeypatch.delenv("SEUIL_ABSTENTION")
    monkeypatch.setattr("support_agent.config.Settings.model_config",
                        {**parametres.get_settings().model_config, "env_file": None})
    assert parametres.seuil_impose() is None


# --- pipeline ----------------------------------------------------------------------------


def test_etapes_dans_l_ordre() -> None:
    etapes = DVC_YAML["stages"]
    assert list(etapes) == ETAPES
    # chaque étape consomme une sortie de la précédente
    assert "data/processed/entrainement.csv" in _chemins(etapes["donnees"]["outs"])
    assert "data/processed/entrainement.csv" in _chemins(etapes["entrainement"]["deps"])
    assert "models/support.joblib" in _chemins(etapes["entrainement"]["outs"])
    for etape in ("validation", "bilan", "registre"):
        assert "models/support.joblib" in _chemins(etapes[etape]["deps"])
    # le registre passe après les mesures qu'il enregistre
    for mesure in ("models/eval_validation.json", "models/bilan_tickets.json"):
        assert mesure in _chemins(etapes["registre"]["deps"])


def test_etape_index_independante_du_modele() -> None:
    """T23 : l'ingestion ne dépend pas du modèle, et le modèle ne dépend pas d'elle."""
    etapes = DVC_YAML["stages"]
    index = etapes["index"]
    assert index["cmd"] == "python -m support_agent.rag.ingestion"
    assert {"kb", "data/sample/base_connaissances.csv",
            "support_agent/rag/decoupage.py"} <= set(_chemins(index["deps"]))
    assert "models/support.joblib" not in _chemins(index["deps"])
    for nom in ("entrainement", "validation", "bilan", "registre"):
        assert not any(d.startswith(("kb", "support_agent/rag", "data/chroma"))
                       for d in _chemins(etapes[nom]["deps"])), nom
    assert "outs" not in index  # ChromaDB réécrit ses fichiers à la lecture : pas suivi
    assert "models/index_kb.json" in _chemins(etapes["eval_rag"]["deps"])
    assert "data/chroma/" in (RACINE / ".gitignore").read_text(encoding="utf-8").split()


def _suivis_par_dvc() -> set[str]:
    """Chemins que DVC fournit (dvc pull / dvc repro) : absents d'un simple git clone."""
    sorties = {s for e in DVC_YAML["stages"].values() for s in _chemins(e.get("outs", []))}
    ajoutes = {str(f.relative_to(RACINE).with_suffix("")).replace("\\", "/")
               for f in RACINE.rglob("*.dvc") if ".dvc" not in f.parent.parts}
    return sorties | ajoutes


def test_dependances_existent_et_parametres_declares() -> None:
    suivis = _suivis_par_dvc()
    assert "data/raw" in suivis  # données brutes : data/raw.dvc
    for nom, etape in DVC_YAML["stages"].items():
        for dep in _chemins(etape["deps"]):
            if dep in suivis:  # fourni par DVC, pas par Git : la CI n'a qu'un git clone
                continue
            assert (RACINE / dep).exists(), (nom, dep)
        for param in etape.get("params", []):
            section, cle = param.split(".")
            assert cle in PARAMS[section], (nom, param)
        assert etape["cmd"].startswith("python -m support_agent."), nom


def test_mesures_versionnees_dans_git_et_sorties_ignorees() -> None:
    ignores = (RACINE / ".gitignore").read_text(encoding="utf-8")
    for nom, etape in DVC_YAML["stages"].items():
        for metrique in etape.get("metrics", []):
            chemin, options = next(iter(metrique.items()))
            assert options == {"cache": False}, nom  # petits JSON gardés dans Git
            assert (RACINE / chemin).is_file(), chemin
        for sortie in _chemins(etape.get("outs", [])):
            # gros fichiers : dans le cache DVC et le remote, jamais dans Git
            assert any(motif in ignores for motif in ("data/processed/", "models/*.joblib")), sortie
    assert "data/raw/" in ignores and "models/*.joblib" in ignores


def test_jeu_independant_jamais_evalue_par_le_pipeline() -> None:
    for nom, etape in DVC_YAML["stages"].items():
        assert "independant" not in etape["cmd"], nom
        if nom != "donnees":  # « donnees » lit ses textes seulement pour l'anti-fuite
            assert "data/eval/jeu_independant.csv" not in _chemins(etape["deps"]), nom


def test_verrou_du_pipeline() -> None:
    """dvc.lock (dans Git) fixe les empreintes : `dvc repro` sait ce qui a changé."""
    verrou = yaml.safe_load((RACINE / "dvc.lock").read_text(encoding="utf-8"))
    assert set(verrou["stages"]) == set(ETAPES)
    entrainement = verrou["stages"]["entrainement"]
    assert entrainement["params"]["params.yaml"]["modele.C"] == PARAMS["modele"]["C"]
    sortie = next(o for o in entrainement["outs"] if o["path"] == "models/support.joblib")
    assert len(sortie["md5"]) == 32


# --- données et remote ---------------------------------------------------------------------


def test_donnees_brutes_versionnees() -> None:
    fiche = yaml.safe_load((RACINE / "data" / "raw.dvc").read_text(encoding="utf-8"))
    sortie = fiche["outs"][0]
    assert sortie["path"] == "raw" and sortie["md5"].endswith(".dir")
    assert sortie["nfiles"] >= 50  # Tobi-Bueck, Super User, Stack Exchange, CLINC150


def test_remote_par_defaut() -> None:
    config = configparser.ConfigParser()
    config.read(RACINE / ".dvc" / "config", encoding="utf-8")
    assert config["core"]["remote"] == "stockage"
    assert config["'remote \"stockage\"'"]["url"] == "../../agent-support-dvc"
    assert "autostage" not in config["core"]  # DVC ne fait jamais « git add » à notre place
    ignores = (RACINE / ".dvc" / ".gitignore").read_text(encoding="utf-8").split()
    assert {"/cache", "/tmp", "/config.local"} <= set(ignores)  # identifiants hors de Git


@pytest.mark.skipif(shutil.which("dvc") is None or not (RACINE / ".git").exists(),
                    reason="dvc non installé ou dossier hors d'un dépôt Git")
def test_dvc_lit_le_pipeline() -> None:
    r = subprocess.run(["dvc", "dag", "--md"], cwd=RACINE, capture_output=True, text=True,
                       timeout=120)
    assert r.returncode == 0, r.stderr
    for etape in ETAPES:
        assert etape in r.stdout


def test_cache_dvc_hors_de_l_image_docker() -> None:
    ignores = (RACINE / ".dockerignore").read_text(encoding="utf-8").split()
    assert ".dvc" in ignores and "**/*.dvc" in ignores  # sinon ~90 Mo envoyés à chaque build
