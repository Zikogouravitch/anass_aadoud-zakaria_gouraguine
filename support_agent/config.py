"""Configuration centrale : chemins du projet et variables d'environnement (.env)."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def dossier(variable: str, defaut: Path) -> Path:
    """Dossier lu dans une variable d'environnement (Docker, installation), sinon `defaut`."""
    valeur = os.environ.get(variable, "").strip()
    return Path(valeur).expanduser().resolve() if valeur else defaut


def remplacer_atomiquement(chemin: Path, ecrire: Callable[[Path], object]) -> Path:
    """Écrit dans un fichier temporaire du même dossier, puis le renomme sur `chemin`.

    Le fichier n'est jamais lu à moitié écrit (l'API peut le charger pendant ce temps), un
    échec laisse l'ancien intact, et seul le droit d'écrire dans le DOSSIER est nécessaire :
    on remplace même un fichier copié par root dans un volume Docker.
    """
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_name(f".{chemin.name}.tmp")
    try:
        ecrire(temporaire)
        os.replace(temporaire, chemin)
    finally:
        temporaire.unlink(missing_ok=True)
    return chemin


RACINE = Path(__file__).resolve().parent.parent
DATA = dossier("DATA_DIR", RACINE / "data")  # sample/, eval/, raw/, processed/
SAMPLE = DATA / "sample"
MODELS = dossier("MODELS_DIR", RACINE / "models")  # support.joblib et mesures
TICKETS = dossier("TICKETS_DIR", RACINE / "tickets")  # conversations, tickets, avis

CATEGORIES: tuple[str, ...] = (
    "compte_acces",
    "facturation",
    "logiciel",
    "materiel",
    "panne_service",
    "reseau",
    "securite",
)
HORS_SUJET = "hors_sujet"
# Étiquettes apprises par le modèle : les 7 catégories IT + le hors sujet (refus poli)
ETIQUETTES: tuple[str, ...] = (*CATEGORIES, HORS_SUJET)
PRIORITES: tuple[str, ...] = ("low", "medium", "high")
INDETERMINE = "INDETERMINE"

RAW = DATA / "raw"  # téléchargements (hors Git)
PROCESSED = DATA / "processed"  # jeu d'entraînement construit (hors Git)
EVAL = DATA / "eval"  # jeux d'évaluation écrits à la main (versionnés)


class Settings(BaseSettings):
    """Valeurs lues dans l'environnement ou dans le fichier .env."""

    model_config = SettingsConfigDict(env_file=RACINE / ".env", extra="ignore")

    jwt_secret: str = ""  # signe les jetons de connexion (32 caractères au moins)
    jwt_duree_minutes: int = 30  # durée de validité d'un jeton
    api_url: str = "http://localhost:8000"
    seuil_abstention: float = 0.50
    ollama_active: bool = False
    ollama_url: str = "http://localhost:11434"


def get_settings() -> Settings:
    return Settings()
