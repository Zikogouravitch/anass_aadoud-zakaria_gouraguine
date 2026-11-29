"""Configuration centrale : chemins du projet et variables d'environnement (.env)."""

from __future__ import annotations

import os
import sys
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


PAQUET = Path(__file__).resolve().parent
RACINE = PAQUET.parent
# Deux façons de lancer l'application :
# - depuis les sources (dépôt Git, Docker) : tout est dans le dossier du projet ;
# - installée avec pip (paquet .whl, T16) : les fichiers en lecture seule (base de
#   connaissances, jeux d'évaluation, thème) sont DANS le paquet ; ce qui s'écrit (modèle,
#   données téléchargées, tickets, comptes) va dans ~/.support_agent ou SUPPORT_AGENT_HOME.
# Installé par pip = rangé dans site-packages ; exécutable Windows (.exe, T17) = « gelé »
# par PyInstaller ; sinon sources (y compris /app dans Docker)
GELE = bool(getattr(sys, "frozen", False))
DEPUIS_LES_SOURCES = not (GELE or {"site-packages", "dist-packages"} & set(PAQUET.parts))
RESSOURCES = RACINE / "data" if DEPUIS_LES_SOURCES else PAQUET / "donnees"
ACCUEIL = dossier("SUPPORT_AGENT_HOME",
                  RACINE if DEPUIS_LES_SOURCES else Path.home() / ".support_agent")
THEME_STREAMLIT = (RACINE / ".streamlit" / "config.toml" if DEPUIS_LES_SOURCES
                   else RESSOURCES / "streamlit" / "config.toml")
DATA = dossier("DATA_DIR", ACCUEIL / "data")  # sample/, eval/, raw/, processed/
# Commande à conseiller quand le modèle manque
COMMANDE_ENTRAINEMENT = ("python -m support_agent.datasets.construire && "
                         "python -m support_agent.train" if DEPUIS_LES_SOURCES
                         else "support-agent-train")


def _lecture(nom: str) -> Path:
    """Fichiers versionnés : ceux de DATA s'ils y sont (sources, Docker), sinon ceux du paquet."""
    candidat = DATA / nom
    return candidat if candidat.is_dir() else RESSOURCES / nom


SAMPLE = _lecture("sample")
MODELS = dossier("MODELS_DIR", ACCUEIL / "models")  # support.joblib et mesures
TICKETS = dossier("TICKETS_DIR", ACCUEIL / "tickets")  # conversations, tickets, avis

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
EVAL = _lecture("eval")  # jeux d'évaluation écrits à la main (versionnés)


class Settings(BaseSettings):
    """Valeurs lues dans l'environnement ou dans le fichier .env."""

    # .env du projet (sources) ou du dossier ~/.support_agent (paquet installé)
    model_config = SettingsConfigDict(env_file=ACCUEIL / ".env", extra="ignore")

    jwt_secret: str = ""  # signe les jetons de connexion (32 caractères au moins)
    jwt_duree_minutes: int = 30  # durée de validité d'un jeton
    api_url: str = "http://localhost:8000"
    seuil_abstention: float = 0.50
    ollama_active: bool = False
    ollama_url: str = "http://localhost:11434"


def get_settings() -> Settings:
    return Settings()
