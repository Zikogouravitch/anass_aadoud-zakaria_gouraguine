"""Tests de T12 : la mesure finale existe, n'a été faite qu'une fois, et les chiffres affichés
par l'application et la doc sont bien les siens.

Critère de fin : tableau F1 macro, top-1, top-3, cas critiques manqués, hors sujet refusés,
mesuré UNE fois sur le jeu indépendant, comparé à la mesure de départ (T7).
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from support_agent import evaluer
from support_agent.config import EVAL, MODELS, RACINE
from support_agent.data import charger_base
from support_agent.ui import composants

FINAL = MODELS / "eval_independant.json"
TRACE = MODELS / "independant_lu.json"
DEPART = MODELS / "eval_validation.json"
LIEN = MODELS / "mesure_finale.json"
CHAMPION = MODELS / "champion.json"


def _lire(chemin: Any) -> Any:
    return json.loads(chemin.read_text(encoding="utf-8"))


def test_une_seule_lecture_tracee() -> None:
    lectures = _lire(TRACE)
    assert len(lectures) == 1  # jamais relu
    final = _lire(FINAL)
    assert lectures[0]["date"] == final["date"] and lectures[0]["f1_macro"] == final["f1_macro"]
    assert "relecture" not in json.dumps(final)  # pas de --relire
    # le jeu n'a pas changé depuis la lecture (même empreinte que le fichier actuel)
    assert final["empreinte_jeu"] == evaluer.empreinte(EVAL / "jeu_independant.csv")
    assert lectures[0]["empreinte_jeu"] == final["empreinte_jeu"]


def test_une_seconde_lecture_est_refusee() -> None:
    with pytest.raises(evaluer.LectureInterdite, match="déjà lu"):
        evaluer.verifier_acces("independant", final=True, relire=False, trace=TRACE)


def test_mesure_finale_et_depart() -> None:
    final, depart = _lire(FINAL), _lire(DEPART)
    assert final["lignes"] == 126 and depart["lignes"] == 120
    # même modèle que la mesure de départ : la validation redonne les chiffres de T7
    assert (depart["f1_macro"], depart["top1"], depart["top3"]) == (0.917, 0.848, 0.962)
    assert depart["critiques"] == {"total": 30, "manques": 0}
    # même modèle : le fichier a été réentraîné par DVC, mais les prédictions sont identiques
    assert depart["empreinte_predictions"] == _lire(LIEN)["modele_mesure"][
        "empreinte_predictions_validation"]
    # résultats finaux (ne pas « corriger » : le jeu indépendant ne sert qu'à mesurer)
    assert (final["f1_macro"], final["top1"], final["top3"]) == (0.82, 0.812, 0.973)
    assert final["critiques"] == {"total": 32, "manques": 6}
    assert (final["hors_sujet"]["refuses"], final["hors_sujet"]["total"]) == (10, 14)


def test_chiffres_de_l_ecran_de_connexion() -> None:
    """L'écran de connexion affiche les chiffres de la mesure finale, pas ceux de la validation."""
    final = _lire(FINAL)
    chiffres = dict((libelle, valeur) for valeur, libelle in composants.CHIFFRES_CONNEXION)
    assert chiffres["KB articles"] == str(len(charger_base()))
    assert chiffres["F1 on unseen tickets"] == f"{final['f1_macro']:.2f}"
    assert chiffres["right article in top 3"] == f"{final['top3']:.0%}"
    panneau = composants.panneau_connexion()
    for valeur, libelle in composants.CHIFFRES_CONNEXION:
        assert f"<b>{valeur}</b><span>{libelle}</span>" in panneau


def test_resultats_documentes() -> None:
    texte = (RACINE / "docs" / "RESULTS_Partie20_T12.md").read_text(encoding="utf-8")
    final = _lire(FINAL)
    for attendu in ("0,82", "0,812", "0,973", "6 / 32", "10 / 14", "0,917"):
        assert attendu in texte, attendu
    assert final["date"][:10] in texte


def test_la_mesure_vaut_pour_le_champion() -> None:
    """Partie 20 : la mesure finale (faite une fois) s'applique au champion du registre."""
    lien, final, champion = _lire(LIEN), _lire(FINAL), _lire(CHAMPION)
    assert lien["meme_modele"] is True
    assert lien["mesure"]["date"] == final["date"]
    assert lien["mesure"]["empreinte_jeu"] == final["empreinte_jeu"]
    assert lien["modele_mesure"]["empreinte_fichier"] == final["modele"]["empreinte"]
    assert champion["version"] == lien["champion"]["version"]
    assert champion["empreinte_predictions"] == lien["champion"]["empreinte_predictions"] \
        == lien["modele_mesure"]["empreinte_predictions_validation"] \
        == _lire(DEPART)["empreinte_predictions"]
    hyper = final["modele"]["hyper"]  # mêmes hyperparamètres que le modèle mesuré
    assert {k: float(champion["params"][f"modele.{k}"]) for k in hyper} == hyper
