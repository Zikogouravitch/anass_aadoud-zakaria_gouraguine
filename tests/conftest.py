"""Outils partagés : un faux encodeur rapide (sac de mots haché) à la place de MiniLM."""

from __future__ import annotations

import os
import re
import zlib
from typing import Any

import numpy as np
import pandas as pd
import pytest

from support_agent.kb import BaseConnaissances
from support_agent.modele import Hyper, ModeleSupport
from support_agent.ui.client import ClientAPI

# Les tests n'utilisent jamais le vrai Ollama du poste (OLLAMA_ACTIVE=auto le détecterait) :
# les tests du LLM remplacent la sonde ou le client (get_settings lit l'environnement à l'appel).
os.environ["OLLAMA_ACTIVE"] = "false"
VRAI_ETAT_LLM = ClientAPI.etat_llm  # remplacée pour l'interface (stats_vides), testée à part


class FauxEncodeur:
    """Vecteur normalisé de mots hachés : deux textes qui partagent des mots se ressemblent."""

    dim = 256

    def mots(self) -> frozenset[str]:
        """Petit dictionnaire anglais (le vrai vient du tokenizer de MiniLM)."""
        return frozenset({"promised", "ransom", "stole", "tone", "renew", "chop", "stop",
                          "my", "the", "printer", "offline", "is"})

    def encode(self, textes: list[str]) -> np.ndarray:
        sortie = np.zeros((len(textes), self.dim), dtype=np.float32)
        for i, t in enumerate(textes):
            for m in re.findall(r"[a-z0-9]+", t.lower()):
                sortie[i, zlib.crc32(m.encode()) % self.dim] += 1.0
        normes = np.linalg.norm(sortie, axis=1, keepdims=True)
        return sortie / np.where(normes == 0, 1, normes)


HORS_SUJET = [
    "What is the weather in Paris", "Tell me a joke please", "Book a flight to Rome",
    "Give me a pasta recipe", "Who won the football match", "Play some jazz music",
    "How many calories in an apple", "Set an alarm for 7am",
]


@pytest.fixture(scope="session")
def encodeur() -> FauxEncodeur:
    return FauxEncodeur()


@pytest.fixture(scope="session")
def petit_jeu() -> pd.DataFrame:
    lignes = [(t, "hors_sujet", "clinc150") for t in HORS_SUJET]
    lignes += [
        ("My VPN keeps disconnecting from home", "reseau", "superuser"),
        ("Wi-Fi drops every few minutes", "reseau", "superuser"),
        ("Printer is offline and will not print", "materiel", "superuser"),
        ("Outlook does not receive new emails", "logiciel", "superuser"),
    ]
    return pd.DataFrame(lignes, columns=["text", "categorie", "source"])


@pytest.fixture(scope="session")
def modele(encodeur: FauxEncodeur, petit_jeu: pd.DataFrame) -> ModeleSupport:
    m = ModeleSupport(Hyper(C=1.0, seuil=0.3, min_df=1))
    m.utiliser(encodeur, BaseConnaissances(encodeur))
    return m.entrainer(petit_jeu)


@pytest.fixture(autouse=True)
def stats_vides(monkeypatch: pytest.MonkeyPatch) -> None:
    """L'onglet Statistics s'affiche à chaque exécution de l'interface : sans API réelle
    dans les tests, /stats renvoie des statistiques vides (les tests de T9 le remplacent)."""
    from support_agent.statistiques import calculer
    from support_agent.ui.client import ClientAPI

    monkeypatch.setattr(ClientAPI, "stats", lambda self: calculer([], [], []))
    # T24 : la page de suivi liste « My tickets » ; sans API dans les tests : aucun
    monkeypatch.setattr(ClientAPI, "mes_tickets", lambda self: [])
    # LLM local : éteint (la barre latérale du technicien affiche l'interrupteur)
    monkeypatch.setattr(ClientAPI, "etat_llm", lambda self: {
        "actif": False, "modele": "qwen2.5:3b", "raison": "OLLAMA_ACTIVE=false"})


# --- authentification (T15) -------------------------------------------------------------


def creer_app_test(*args: Any, role: str = "technicien", nom: str = "testeur",
                   **kwargs: Any) -> Any:
    """L'application avec un utilisateur déjà connecté (par défaut un technicien, qui a
    accès à tout) : pour les tests des fonctionnalités. Les contrôles d'accès eux-mêmes
    sont testés sur l'application réelle dans tests/test_auth.py."""
    from support_agent.api.main import creer_app
    from support_agent.comptes import Role
    from support_agent.securite import Utilisateur, utilisateur_courant

    app = creer_app(*args, **kwargs)
    app.dependency_overrides[utilisateur_courant] = lambda: Utilisateur(nom, Role(role))
    return app


def ouvrir_app(role: str = "technicien", page: str = "chat") -> Any:
    """L'interface avec une session déjà ouverte (sans passer par l'écran de connexion),
    sur la page demandée : chat, suivi, fichier ou stats."""
    from streamlit.testing.v1 import AppTest

    from tests.test_ui import APP

    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["jeton"] = "jeton-de-test"
    at.session_state["nom"] = "testeur"
    at.session_state["role"] = role
    at.session_state["page"] = page
    return at


def html_de(at: Any) -> str:
    """Tout le HTML des composants (st.html) de la page affichée."""
    return " ".join(str(h.value) for h in at.html)


def pages_visibles(at: Any) -> list[str]:
    """Libellés de la navigation (barre latérale) ; vide sur l'écran de connexion."""
    return [b.label for b in at.sidebar.button if str(b.key or "").startswith("nav-")]
