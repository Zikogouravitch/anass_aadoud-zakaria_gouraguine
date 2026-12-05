"""Paramètres du pipeline (T19) : `params.yaml`, lu par DVC et par le code.

    donnees.hors_sujet   exemples CLINC150 gardés pour la classe hors sujet
    modele.C             régularisation du LinearSVC
    modele.seuil         confiance minimale ; en dessous, l'agent s'abstient (INDETERMINE)
    modele.min_df        fréquence minimale d'un mot ou d'un n-gramme de caractères (TF-IDF)

`dvc exp run -S modele.C=0.5` change une valeur pour une expérience sans toucher au fichier.
Ordre de priorité du seuil : variable SEUIL_ABSTENTION (ou `.env`) si elle est donnée, sinon
params.yaml, sinon la valeur enregistrée dans le modèle. Sans params.yaml (paquet installé,
exécutable, image Docker), les valeurs par défaut de `Hyper` s'appliquent.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from support_agent.config import RACINE, get_settings
from support_agent.modele import Hyper

PARAMS = RACINE / "params.yaml"


def lire(fichier: Path = PARAMS) -> dict[str, Any]:
    if not fichier.is_file():
        return {}
    donnees = yaml.safe_load(fichier.read_text(encoding="utf-8")) or {}
    if not isinstance(donnees, dict):
        raise ValueError(f"{fichier} : un dictionnaire est attendu")
    return donnees


def seuil_impose() -> float | None:
    """Le seuil donné explicitement par SEUIL_ABSTENTION (environnement ou .env), sinon None."""
    reglages = get_settings()
    return reglages.seuil_abstention if "seuil_abstention" in reglages.model_fields_set else None


def hyper(fichier: Path = PARAMS) -> Hyper:
    """Hyperparamètres de l'entraînement : params.yaml, puis le seuil imposé s'il y en a un."""
    valeurs = {k: v for k, v in (lire(fichier).get("modele") or {}).items()
               if k in Hyper.__dataclass_fields__}
    h = Hyper(**valeurs)
    impose = seuil_impose()
    return h if impose is None else Hyper(**{**h.__dict__, "seuil": impose})


def seuil(par_defaut: float, fichier: Path = PARAMS) -> float:
    """Seuil d'abstention à l'usage : imposé, sinon params.yaml, sinon `par_defaut`."""
    impose = seuil_impose()
    if impose is not None:
        return impose
    valeur = (lire(fichier).get("modele") or {}).get("seuil")
    return float(valeur) if valeur is not None else par_defaut
