"""Tests de T13 (1/2) : le compte rendu final est complet et reprend les vraies mesures."""

from __future__ import annotations

import json
from typing import Any

from support_agent.config import MODELS, RACINE

RAPPORT = RACINE / "docs" / "RAPPORT.md"


def _json(nom: str) -> Any:
    return json.loads((MODELS / nom).read_text(encoding="utf-8"))


def test_rapport_complet() -> None:
    rapport = RAPPORT.read_text(encoding="utf-8")
    for section in ("## 1. Résumé", "## 2. Problème et objectif", "## 3. Architecture",
                    "## 4. Données", "## 5. Choix du modèle", "## 6. Résultats",
                    "## 7. Qualité et livraison", "## 8. Écarts avec le cadrage",
                    "## 9. Limites et intégrité", "## 10. Suite proposée", "## 11. Organisation"):
        assert section in rapport, section
    assert "```mermaid" in rapport
    for notion in ("DVC", "MLflow", "multi-étapes", "secret", "Trivy",  # semaine 4
                   "ChromaDB", "Ollama", "injection", "citant"):  # semaine 5
        assert notion in rapport, notion


def test_chiffres_du_rapport_identiques_aux_mesures() -> None:
    """Le rapport reprend la mesure finale sans l'arrondir, et la lecture unique."""
    rapport = RAPPORT.read_text(encoding="utf-8")
    final = _json("eval_independant.json")
    attendus = [f"{final['f1_macro']:.2f}".replace(".", ","),
                *(f"{final[k]:.3f}".replace(".", ",") for k in ("top1", "top3")),
                f"{final['critiques']['manques']} / {final['critiques']['total']}",
                f"{final['hors_sujet']['refuses']} / {final['hors_sujet']['total']}",
                _json("independant_lu.json")[0]["empreinte_jeu"]]
    for valeur in attendus:
        assert valeur in rapport, valeur


def test_rapport_relie_la_mesure_au_champion() -> None:
    rapport = RAPPORT.read_text(encoding="utf-8")
    lien = _json("mesure_finale.json")
    assert lien["champion"]["empreinte_predictions"] in rapport
    assert "models/mesure_finale.json" in rapport


def test_organisation_des_parties() -> None:
    rapport = RAPPORT.read_text(encoding="utf-8")
    organisation = rapport[rapport.index("## 11. Organisation"):]
    for ligne in ("| 21 | T13 (1/2) compte rendu final | Zakaria |",
                  "| 22 | T13 (2/2) démonstration, README final, `v1.0.0` | Anass |",
                  "`v1.1.0` | Zakaria | 5 |"):
        assert ligne in organisation, ligne
