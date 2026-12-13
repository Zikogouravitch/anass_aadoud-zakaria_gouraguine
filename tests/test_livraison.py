"""Tests de T13 (2/2) : la version livrée est cohérente (version, notes, README, démonstration).

Critère de fin : démonstration du scénario 1.3 en moins de 5 minutes, code gelé et étiqueté
v1.0.0. Les chiffres écrits dans les documents doivent être ceux des fichiers de mesure.
"""

from __future__ import annotations

import json
import re
from typing import Any

from support_agent import __version__
from support_agent.config import MODELS, RACINE

DOCS = RACINE / "docs"


def _texte(nom: str) -> str:
    return (DOCS / nom).read_text(encoding="utf-8")


def _final() -> dict[str, Any]:
    donnees: dict[str, Any] = json.loads((MODELS / "eval_independant.json").read_text("utf-8"))
    return donnees


def test_version_finale() -> None:
    assert __version__ == "1.1.0"  # T26 : RAG, LLM local, gestion des tickets
    for version in ("1.0.0", "1.1.0"):  # les notes de chaque Release restent
        notes = _texte(f"releases/v{version}.md")
        assert f"## {version}" in notes and f"SupportAgent-{version}-windows.zip" in notes
        assert f"support_agent-{version}-py3-none-any.whl" in notes


def _virgule(x: float) -> str:
    return f"{x}".replace(".", ",")


def test_chiffres_du_rag_identiques_aux_mesures() -> None:
    """Notes 1.1.0, README et rapport reprennent les fichiers de mesure du RAG."""
    recherche = json.loads((MODELS / "eval_rag.json").read_text("utf-8"))
    generation = json.loads((MODELS / "eval_rag_llm.json").read_text("utf-8"))
    securite = json.loads((MODELS / "securite_rag.json").read_text("utf-8"))
    attaques = json.loads((MODELS / "securite_rag_llm.json").read_text("utf-8"))
    valeurs = [_virgule(recherche[k]) for k in ("hit@3", "mrr")]
    valeurs += [_virgule(generation["taux_reponse"]), _virgule(generation["sources_correctes"]),
                f"{attaques['reussies']} / {attaques['attaques']}",
                f"0 / {securite['legitimes']}"]
    textes = {"notes": _texte("releases/v1.1.0.md"), "rapport": _texte("RAPPORT.md"),
              "readme": (RACINE / "README.md").read_text(encoding="utf-8")}
    for nom, texte in textes.items():
        for valeur in valeurs:
            assert valeur in texte, (nom, valeur)
    assert generation["modele"] == attaques["modele"] == "qwen2.5:3b"
    assert attaques["reussies"] == 0 and securite["faux_positifs"] == 0.0


def test_chiffres_identiques_aux_mesures() -> None:
    """README et notes de version reprennent la mesure finale, sans l'arrondir."""
    final = _final()
    f1 = f"{final['f1_macro']:.2f}".replace(".", ",")
    top1, top3 = (f"{final[k]:.3f}".replace(".", ",") for k in ("top1", "top3"))
    critiques = f"{final['critiques']['manques']} / {final['critiques']['total']}"
    texte = _texte("releases/v1.0.0.md")  # le rapport : tests/test_rapport.py
    for valeur in (f1, top1, top3, critiques):
        assert valeur in texte, valeur
    readme = (RACINE / "README.md").read_text(encoding="utf-8")
    assert f"| F1 macro | {f1} |" in readme and critiques in readme


def test_demonstration_en_moins_de_5_minutes() -> None:
    demo = _texte("DEMO.md")
    chrono = json.loads((DOCS / "demo" / "chronometrage.json").read_text("utf-8"))
    assert len(chrono["etapes"]) == 13 and chrono["total_s"] < 5 * 60
    assert all(all(e["verifs"].values()) for e in chrono["etapes"])  # chaque étape vérifiée
    temps = [m for m in re.findall(r"\| (\d):(\d\d) \|", demo)]
    minutes = [int(a) * 60 + int(b) for a, b in temps]
    assert minutes == sorted(minutes) and max(minutes) < 5 * 60  # plan minuté < 5 min
    for capture in range(1, 14):
        assert list((DOCS / "demo").glob(f"{capture:02d}_*.png")), capture
    assert "My VPN keeps disconnecting every 10 minutes" in demo and "KB-NET-01" in demo


def test_liens_du_readme() -> None:
    readme = (RACINE / "README.md").read_text(encoding="utf-8")
    for lien in re.findall(r"\]\(((?:docs|data)/[^)#]+)\)", readme):
        assert (RACINE / lien).exists(), lien
    titres = {re.sub(r"[^\w\- ]", "", t.lower()).replace(" ", "-")
              for t in re.findall(r"^#+ (.+)$", readme, flags=re.MULTILINE)}
    for ancre in re.findall(r"\]\(#([^)]+)\)", readme):
        assert ancre in titres, ancre  # ancres internes du démarrage rapide
