"""Tests de T20 : suivi MLflow, registre, seuils, promotion, alias champion.

Critère de fin : chaque pipeline crée un run et une version ; seule une version qui respecte
les seuils peut devenir champion ; le champion est noté dans models/champion.json (Git) ;
la CI échoue si un modèle ne respecte pas les seuils.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import pytest

from support_agent import registre
from support_agent.evaluer import empreinte_predictions
from support_agent.modele import Prediction


def _mesures(dossier: Path, f1: float = 0.917, empreinte: str = "aaaa11112222",
             critiques: int = 0, en_trop: int = 0) -> Path:
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "metrics.json").write_text(json.dumps({
        "version": "0.15.0", "lignes": 10721, "duree_s": 100.0,
        "hyper": {"C": 1.0, "seuil": 0.5, "min_df": 2},
        "test_20pct": {"f1_macro": 0.89, "exactitude": 0.892}}), encoding="utf-8")
    (dossier / "eval_validation.json").write_text(json.dumps({
        "f1_macro": f1, "top1": 0.848, "top3": 0.962, "abstention": 0.083,
        "exactitude_reponses_donnees": 0.936, "critiques": {"total": 30, "manques": critiques},
        "hors_sujet": {"refuses": 12}, "empreinte_predictions": empreinte}), encoding="utf-8")
    (dossier / "bilan_tickets.json").write_text(json.dumps({
        "tickets_corrects": 10, "tickets_en_trop": en_trop, "tickets_manques": 0,
        "conversations_conformes": 29}), encoding="utf-8")
    (dossier / "support.joblib").write_bytes(b"modele de test")
    return dossier


@pytest.fixture
def base(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Base MLflow neuve dans un dossier temporaire (rien n'est écrit dans le projet)."""
    monkeypatch.chdir(tmp_path)
    uri = f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    monkeypatch.setattr(registre, "_commit_git", lambda: "abc1234")
    return uri


# --- règles pures -----------------------------------------------------------------------


def test_indicateurs_et_seuils(tmp_path: Path) -> None:
    m = registre.indicateurs(registre.resultats(_mesures(tmp_path)))
    assert m["f1_macro"] == 0.917 and m["test20_f1_macro"] == 0.89
    assert m["tickets_corrects"] == 10.0 and registre.echecs_seuils(m) == []
    mauvais = {**m, "f1_macro": 0.8, "critiques_manques": 2.0, "tickets_en_trop": 1.0}
    echecs = registre.echecs_seuils(mauvais)
    assert any("f1_macro" in e for e in echecs) and any("critiques" in e for e in echecs)
    assert any("en_trop" in e for e in echecs)


@dataclass
class Version:
    version: str
    tags: dict[str, str] = field(default_factory=dict)


def test_decisions() -> None:
    m = {"f1_macro": 0.917}
    champion = Version("1", {"empreinte_predictions": "aaa", "f1_macro": "0.917"})
    assert registre.comparer(m, "aaa", None, ["f1"])[0] == "rejete"
    assert registre.comparer(m, "aaa", None, [])[0] == "champion"
    assert registre.comparer(m, "aaa", champion, [])[0] == "identique"
    assert registre.comparer({"f1_macro": 0.934}, "bbb", champion, [])[0] == "challenger"
    assert registre.comparer({"f1_macro": 0.92}, "bbb", champion, [])[0] == "moins_bon"
    reference = {"version": "1", "empreinte_predictions": "aaa"}
    assert registre.comparer(m, "aaa", None, [], reference)[0] == "champion"  # reproduit
    assert registre.comparer(m, "bbb", None, [], reference)[0] == "challenger"


def test_empreinte_des_predictions() -> None:
    def p(cat: str, conf: float) -> Prediction:
        return Prediction("t", cat, cat, conf, "medium", False, [{"id": "KB-NET-01"}])

    a = empreinte_predictions([p("reseau", 0.94712), p("materiel", 0.5)])
    assert a == empreinte_predictions([p("reseau", 0.94709), p("materiel", 0.5)])  # 10⁻⁴
    assert a != empreinte_predictions([p("reseau", 0.9), p("materiel", 0.5)])
    assert len(a) == 12


def test_params_et_empreintes_dvc(tmp_path: Path) -> None:
    f = tmp_path / "params.yaml"
    f.write_text("modele:\n  C: 1.0\n  seuil: 0.5\ndonnees:\n  hors_sujet: 1500\n",
                 encoding="utf-8")
    assert registre.params_a_plat(f) == {"modele.C": 1.0, "modele.seuil": 0.5,
                                          "donnees.hors_sujet": 1500}
    assert registre.params_a_plat(tmp_path / "absent.yaml") == {}
    verrou = tmp_path / "dvc.lock"
    verrou.write_text("schema: '2.0'\nstages:\n  donnees:\n    outs:\n"
                      "    - path: data/processed/entrainement.csv\n      md5: d1\n"
                      "  entrainement:\n    outs:\n    - path: models/support.joblib\n"
                      "      md5: m1\n", encoding="utf-8")
    assert registre.empreintes_dvc(verrou) == {"dvc_donnees": "d1", "dvc_modele": "m1"}
    assert registre.empreintes_dvc(tmp_path / "absent.lock") == {}


def test_modele_au_format_mlflow() -> None:
    class Faux:
        def predire(self, texte: str) -> Prediction:
            return Prediction(texte, "reseau", "reseau", 0.9, "medium", False,
                              [{"id": "KB-NET-01"}])

    m = registre.ModeleMLflow()
    m.modele = Faux()
    sortie = m.predict(None, pd.DataFrame({"text": ["VPN down", "no network"]}))
    assert sortie.to_dict("records")[0] == {"categorie": "reseau", "confiance": 0.9,
                                            "priorite": "medium", "critique": False,
                                            "article": "KB-NET-01"}
    entrees = [c.name for c in registre.signature().inputs.inputs]
    assert entrees == ["text"]


# --- MLflow pour de vrai (base temporaire) -----------------------------------------------


def test_runs_versions_et_champion(base: str, tmp_path: Path,
                                   monkeypatch: pytest.MonkeyPatch) -> None:
    from mlflow import MlflowClient

    d = _mesures(tmp_path / "m1")
    b1 = registre.enregistrer(d, uri=base)
    assert (b1["version"], b1["decision"]) == ("1", "champion")
    champion = json.loads((d / "champion.json").read_text(encoding="utf-8"))
    assert champion["version"] == "1" and champion["empreinte_predictions"] == "aaaa11112222"
    assert champion["commit_git"] == "abc1234"

    client = MlflowClient(base, base)
    run = client.get_run(b1["run_id"])
    assert run.data.metrics["f1_macro"] == 0.917  # métriques
    assert "modele.C" in run.data.params  # paramètres de params.yaml
    fichiers = {f.path for f in client.list_artifacts(b1["run_id"], "mesures")}
    assert "mesures/eval_validation.json" in fichiers  # fichiers de mesure
    assert str(client.get_model_version_by_alias(registre.NOM_MODELE, "champion").version) == "1"

    b2 = registre.enregistrer(d, uri=base)  # même modèle : reconnu, champion inchangé
    assert (b2["version"], b2["decision"], b2["champion"]) == ("2", "identique", "1")

    d3 = _mesures(tmp_path / "m3", f1=0.934, empreinte="bbbb33334444")
    b3 = registre.enregistrer(d3, uri=base)
    assert b3["decision"] == "challenger"
    assert str(client.get_model_version_by_alias(registre.NOM_MODELE, "challenger").version) == "3"

    d4 = _mesures(tmp_path / "m4", f1=0.80, empreinte="cccc", critiques=3)
    b4 = registre.enregistrer(d4, uri=base)
    assert b4["decision"] == "rejete" and not b4["seuils_respectes"]

    sortie = tmp_path / "champion_promu.json"
    with pytest.raises(SystemExit, match="ne respecte pas les seuils"):
        registre.promouvoir("4", "essai", uri=base, fichier=sortie)
    monkeypatch.setattr(registre, "params_a_plat", lambda: {"modele.min_df": 1})
    with pytest.raises(SystemExit, match="différents de params.yaml"):
        registre.promouvoir("3", "essai", uri=base, fichier=sortie)
    monkeypatch.setattr(registre, "params_a_plat", lambda: {})
    promu = registre.promouvoir("3", "F1 meilleur sur la validation", uri=base, fichier=sortie)
    assert promu["version"] == "3" and promu["raison"] == "F1 meilleur sur la validation"
    assert str(client.get_model_version_by_alias(registre.NOM_MODELE, "champion").version) == "3"
    assert str(client.get_model_version_by_alias(registre.NOM_MODELE, "precedent").version) == "1"


def test_base_neuve_avec_champion_json(base: str, tmp_path: Path) -> None:
    """Autre PC ou CI : pas de champion dans la base, mais models/champion.json dans Git."""
    d = _mesures(tmp_path / "m")
    reference = {"version": "7", "empreinte_predictions": "aaaa11112222"}
    (d / "champion.json").write_text(json.dumps(reference), encoding="utf-8")
    b = registre.enregistrer(d, uri=base)
    assert b["decision"] == "champion" and "reproduit" in b["explication"]
    assert json.loads((d / "champion.json").read_text(encoding="utf-8")) == reference  # intact
    assert "| Modèle reproduit à l'identique | oui |" in registre.rapport(d)

    d2 = _mesures(tmp_path / "m2", empreinte="autre")
    (d2 / "champion.json").write_text(json.dumps(reference), encoding="utf-8")
    b2 = registre.enregistrer(d2, uri=f"{base[:-9]}autre.db")
    assert b2["decision"] == "challenger"
    assert "| Modèle reproduit à l'identique | non |" in registre.rapport(d2)


def test_ligne_de_commande(base: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                           capsys: pytest.CaptureFixture[str]) -> None:
    d = _mesures(tmp_path / "models")
    monkeypatch.setattr(registre, "CHAMPION", d / "champion.json")
    original = registre.enregistrer
    monkeypatch.setattr(registre, "enregistrer", lambda: original(d, uri=base))
    registre.main(["enregistrer"])
    assert "Version 1 · champion" in capsys.readouterr().out
    registre.main(["champion"])
    assert '"version": "1"' in capsys.readouterr().out
    monkeypatch.setattr(registre, "rapport", lambda: "## Registre MLflow\n")
    registre.main(["rapport"])
    assert "## Registre MLflow" in capsys.readouterr().out
    monkeypatch.setattr(registre, "promouvoir",
                        lambda v, r: {"version": v, "empreinte_predictions": "x"})
    registre.main(["promouvoir", "--version", "1", "--raison", "test"])
    assert "Champion : version 1" in capsys.readouterr().out
    rejet = _mesures(tmp_path / "rejet", f1=0.5, empreinte="z")
    monkeypatch.setattr(registre, "enregistrer", lambda: original(rejet, uri=base))
    with pytest.raises(SystemExit, match="Pipeline refusé"):  # CI : pipeline refusé
        registre.main(["enregistrer"])
    (d / "champion.json").unlink()
    registre.main(["champion"])
    assert "aucun champion" in capsys.readouterr().out


def test_uri_par_defaut(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MLFLOW_TRACKING_URI", raising=False)
    assert registre.uri_suivi().startswith("sqlite:///") and registre.uri_suivi().endswith(
        "/mlflow.db")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "https://dagshub.com/x/y.mlflow")
    assert registre.uri_suivi() == "https://dagshub.com/x/y.mlflow"


def test_chargement_du_modele_et_commit(tmp_path: Path) -> None:
    import joblib

    chemin = tmp_path / "m.joblib"
    joblib.dump({"modele": "x"}, chemin)

    class Contexte:
        artifacts = {"modele": str(chemin)}

    m = registre.ModeleMLflow()
    m.load_context(Contexte())
    assert m.modele == {"modele": "x"}
    assert isinstance(registre._commit_git(), str)  # vide hors d'un dépôt Git


def test_le_modele_du_pipeline_est_le_champion() -> None:
    """Le modèle servi (dvc.lock / eval_validation.json) est celui de models/champion.json."""
    from support_agent.config import MODELS

    champion = json.loads((MODELS / "champion.json").read_text(encoding="utf-8"))
    validation = json.loads((MODELS / "eval_validation.json").read_text(encoding="utf-8"))
    assert champion["empreinte_predictions"] == validation["empreinte_predictions"]
    assert champion["params"] == {k: str(v) for k, v in registre.params_a_plat().items()}
    assert champion["f1_macro_validation"] == validation["f1_macro"]
    bilan = json.loads((MODELS / "registre.json").read_text(encoding="utf-8"))
    assert bilan["seuils_respectes"] and bilan["empreinte_predictions"] == \
        champion["empreinte_predictions"]
