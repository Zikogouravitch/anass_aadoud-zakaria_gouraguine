"""Configuration centrale : chemins du projet et variables d'environnement (.env)."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)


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
# T23 : guides de procédure en Markdown (versionnés) et base vectorielle ChromaDB construite
# à partir d'eux et des articles (hors Git, refaite par `python -m support_agent.rag.ingestion`)
KB = dossier("KB_DIR", RACINE / "kb" if DEPUIS_LES_SOURCES else RESSOURCES / "kb")
CHROMA = dossier("CHROMA_DIR", DATA / "chroma")
# Secrets Docker (T22) : un fichier par secret, monté en lecture seule par Compose, et
# seulement dans les services qui en ont besoin (ex. /run/secrets/jwt_secret pour l'API)
SECRETS = dossier("SECRETS_DIR", Path("/run/secrets"))


class Settings(BaseSettings):
    """Valeurs lues dans les fichiers secrets, l'environnement ou le fichier .env.

    Ordre (le premier trouvé gagne) : arguments, fichier secret (`SECRETS`, Docker),
    variable d'environnement, `.env`. Chaque valeur est contrôlée : une configuration
    invalide arrête le démarrage avec un message clair au lieu d'un comportement faux.
    """

    # .env du projet (sources) ou du dossier ~/.support_agent (paquet installé)
    model_config = SettingsConfigDict(env_file=ACCUEIL / ".env", extra="ignore")

    # signe les jetons de connexion (32 caractères au moins) ; SecretStr : jamais affiché
    # en clair (repr, journaux, messages d'erreur)
    jwt_secret: SecretStr = SecretStr("")
    jwt_duree_minutes: int = Field(30, ge=1, le=24 * 60)  # durée de validité d'un jeton
    api_url: str = "http://localhost:8000"
    seuil_abstention: float = Field(0.50, ge=0.0, le=1.0)
    # LLM local (Ollama) : "auto" = au démarrage, activé si le serveur répond ET si le modèle
    # est téléchargé, sinon désactivé ; true / false forcent le choix. Un technicien peut
    # ensuite l'activer ou le désactiver depuis l'application (PUT /llm).
    ollama_active: bool | Literal["auto"] = "auto"
    ollama_url: str = "http://localhost:11434"
    # T23 : modèle local (3 milliards de paramètres, ~2 Go) et délai d'une génération
    ollama_modele: str = Field("qwen2.5:3b", min_length=1, max_length=100)
    ollama_delai: float = Field(120.0, gt=0, le=600)
    # T23 : serveur ChromaDB (Docker : http://chroma:8000) ; vide = base locale dans CHROMA
    chroma_url: str = ""

    @field_validator("api_url", "ollama_url")
    @classmethod
    def _adresse_http(cls, valeur: str) -> str:
        if not valeur.startswith(("http://", "https://")):
            raise ValueError("adresse attendue en http:// ou https://")
        return valeur.rstrip("/")

    @field_validator("chroma_url")
    @classmethod
    def _adresse_chroma(cls, valeur: str) -> str:
        if valeur and not valeur.startswith(("http://", "https://")):
            raise ValueError("adresse attendue en http:// ou https://")
        return valeur.rstrip("/")

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # le fichier secret passe avant l'environnement et .env : dans Docker, un vieux
        # JWT_SECRET resté dans un .env ne peut pas remplacer le secret du service
        return init_settings, file_secret_settings, env_settings, dotenv_settings


def get_settings() -> Settings:
    # dossier des secrets seulement s'il existe (hors Docker : environnement et .env)
    return Settings(_secrets_dir=SECRETS if SECRETS.is_dir() else None)  # type: ignore[call-arg]
