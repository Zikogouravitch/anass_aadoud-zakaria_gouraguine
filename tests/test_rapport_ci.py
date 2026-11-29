"""Tests du tableau de résultats de la CI (onglet Summary)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from support_agent import rapport_ci


def _evaluation(**changements: Any) -> dict[str, Any]:
    ev: dict[str, Any] = {
        "lignes": 120, "f1_macro": 0.917, "top1": 0.848, "top3": 0.962, "abstention": 0.083,
        "exactitude_reponses_donnees": 0.936, "temps_moyen_ms": 13.7,
        "critiques": {"total": 30, "manques": 0},
        "hors_sujet": {"total": 15, "refuses": 12, "taux_refus": 0.8, "refus_a_tort": 0},
        "par_classe": {"reseau": {"f1": 0.929}, "securite": {"f1": 0.968}},
    }
    ev.update(changements)
    return ev


BILAN = {"tickets_attendus": 10, "tickets_crees": 10, "tickets_corrects": 10,
         "tickets_en_trop": 0}


def _ecrire(dossier: Path, nom: str, donnees: dict[str, Any]) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / nom).write_text(json.dumps(donnees), encoding="utf-8")


@pytest.fixture
def dossiers(tmp_path: Path) -> tuple[Path, Path]:
    models, processed = tmp_path / "models", tmp_path / "processed"
    _ecrire(processed, "resume.json", {
        "lignes_finales": 10721, "retires_anti_fuite": 16,
        "par_source": {"tobi_bueck": 5785, "superuser": 2695},
        "mots_moyens_par_source": {"tobi_bueck": 60.5, "superuser": 10.0}})
    _ecrire(models, "metrics.json", {"lignes": 10721, "duree_s": 120.0, "test_20pct": {
        "f1_macro": 0.89, "exactitude": 0.892, "abstention": 0.06}})
    _ecrire(models, "eval_validation.json", _evaluation())
    _ecrire(models, "bilan_tickets.json", BILAN)
    return models, processed


def test_rapport_complet(dossiers: tuple[Path, Path]) -> None:
    texte, ok = rapport_ci.rapport(*dossiers)
    assert ok
    for attendu in ("**10721 lignes**", "| tobi_bueck | 5785 | 60.5 |",
                    "F1 macro **0.89**", "| F1 macro | **0.917** | ≥ 0,85 | ✅ |",
                    "| Bon article en top-1 | **84.8%** | ≥ 75 % | ✅ |",
                    "| Cas critiques manqués | **0 / 30** | ≤ 1 | ✅ |",
                    "⚠️ pas encore atteint",  # hors sujet 80 % : affiché, pas bloquant
                    "10 créés · 10 corrects · 0 en trop", "| `reseau` | 0.929 |"):
        assert attendu in texte, attendu


@pytest.mark.parametrize("changement", [
    {"f1_macro": 0.80}, {"top1": 0.70}, {"top3": 0.85},
    {"critiques": {"total": 30, "manques": 2}},
])
def test_regression_bloquante(dossiers: tuple[Path, Path], changement: dict[str, Any]) -> None:
    models, processed = dossiers
    _ecrire(models, "eval_validation.json", _evaluation(**changement))
    texte, ok = rapport_ci.rapport(models, processed)
    assert not ok and "❌" in texte


def test_ticket_en_trop_bloquant(dossiers: tuple[Path, Path]) -> None:
    models, processed = dossiers
    _ecrire(models, "bilan_tickets.json", BILAN | {"tickets_crees": 11, "tickets_en_trop": 1})
    assert not rapport_ci.rapport(models, processed)[1]


def test_fichiers_absents(tmp_path: Path) -> None:
    texte, ok = rapport_ci.rapport(tmp_path / "m", tmp_path / "p")
    assert not ok and "eval_validation.json` absent" in texte


def test_sans_bilan_ni_donnees(dossiers: tuple[Path, Path], tmp_path: Path) -> None:
    models, _ = dossiers
    (models / "bilan_tickets.json").unlink()
    texte, ok = rapport_ci.rapport(models, tmp_path / "vide")
    assert ok and "30 conversations" not in texte and "Données d'entraînement" not in texte


def test_main(dossiers: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,
              capsys: pytest.CaptureFixture[str]) -> None:
    models, processed = dossiers
    monkeypatch.setattr(rapport_ci, "MODELS", models)
    monkeypatch.setattr(rapport_ci, "PROCESSED", processed)
    monkeypatch.setattr(rapport_ci.rapport, "__defaults__", (models, processed))
    rapport_ci.main(["--verifier"])
    assert "Résultats du modèle" in capsys.readouterr().out
    _ecrire(models, "eval_validation.json", _evaluation(f1_macro=0.5))
    with pytest.raises(SystemExit):
        rapport_ci.main(["--verifier"])
    rapport_ci.main([])  # sans --verifier : pas d'échec
