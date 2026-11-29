"""Tests de T14 : graphiques de l'onglet « A file of tickets ».

Critère : après le dépôt d'un fichier, l'onglet affiche les tickets du fichier par
catégorie et par priorité, dans le style de l'onglet Statistics.
"""

from __future__ import annotations

from typing import Any

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from support_agent.config import EVAL
from support_agent.ui import statistiques as ui_stats
from support_agent.ui.client import ClientAPI
from tests.conftest import html_de, ouvrir_app
from tests.test_assist import FauxFichier, _traiter


def _graphiques(at: AppTest) -> list[Any]:
    return list(at.get("vega_lite_chart"))  # la page affichée est celle du fichier


def test_graphiques_apres_depot(monkeypatch: pytest.MonkeyPatch) -> None:
    resultat = _traiter()
    monkeypatch.setattr(ClientAPI, "assist_csv", lambda self, contenu: resultat)
    monkeypatch.setattr(st, "file_uploader", lambda *a, **kw: FauxFichier())
    at = ouvrir_app(page="fichier").run()
    assert len(_graphiques(at)) == 2  # par catégorie, par priorité


def test_pas_de_graphique_sans_fichier() -> None:
    at = ouvrir_app(page="fichier").run()
    assert _graphiques(at) == []
    assert "No file yet" in html_de(at)  # état vide


def test_categories_classees_avec_hors_sujet() -> None:
    resume = _traiter()["resume"]
    graphique = ui_stats.barres(resume["par_categorie"], "Tickets in this file by category")
    assert graphique is not None
    ordre = graphique.to_dict()["layer"][0]["encoding"]["y"]["sort"]
    assert set(ordre[-2:]) == {"Off-topic", "Undetermined"}  # toujours en bas
    valeurs = {ui_stats.LIBELLES.get(k, k): v for k, v in resume["par_categorie"].items()}
    vraies = [valeurs[x] for x in ordre[:-2]]
    assert vraies == sorted(vraies, reverse=True)  # catégories IT : la plus grande en haut


def test_hors_sujet_en_bas_meme_s_il_est_le_plus_grand() -> None:
    graphique = ui_stats.barres({"reseau": 2, "hors_sujet": 9, "securite": 5}, "c")
    assert graphique is not None
    ordre = graphique.to_dict()["layer"][0]["encoding"]["y"]["sort"]
    assert ordre == ["Security", "Network", "Off-topic"]


def test_priorite_garde_son_ordre() -> None:
    graphique = ui_stats.barres({"high": 1, "medium": 5, "low": 2}, "Priority", classer=False)
    assert graphique is not None
    assert graphique.to_dict()["layer"][0]["encoding"]["y"]["sort"] == ["High", "Medium", "Low"]


def test_vrai_fichier_de_validation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le résumé de /assist sur jeu_validation.csv alimente bien les deux graphiques."""
    from fastapi.testclient import TestClient

    from support_agent.stockage import Conversations
    from support_agent.tickets import Tickets
    from tests.conftest import creer_app_test as creer_app
    from tests.test_chat import Bouchon, Reglages

    monkeypatch.setattr("support_agent.api.main.get_settings", lambda: Reglages())
    api = TestClient(creer_app(Bouchon(), Conversations(None), Tickets(None)))
    resume = api.post("/assist/csv", content=(EVAL / "jeu_validation.csv").read_bytes(),
                      headers={"Content-Type": "text/csv"}).json()["resume"]
    assert sum(resume["par_categorie"].values()) == 120
    assert sum(resume["par_priorite"].values()) == 120
    assert ui_stats.barres(resume["par_categorie"], "c") is not None
    assert ui_stats.barres(resume["par_priorite"], "p", classer=False) is not None


def test_hauteur_reserve_le_titre() -> None:
    """Streamlit ajuste le graphique à sa hauteur titre compris (vu dans le navigateur)."""
    for n in (1, 3, 9):
        g = ui_stats.barres({f"c{i}": i + 1 for i in range(n)}, "t")
        assert g is not None
        assert g.to_dict()["height"] == ui_stats.HAUTEUR_TITRE + ui_stats.HAUTEUR_BARRE * n
