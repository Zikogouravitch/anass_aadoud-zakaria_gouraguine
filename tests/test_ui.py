"""Interface (pages Chat et Track a ticket) et client HTTP, sans API réelle."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from support_agent.ui.client import ClientAPI, ErreurAPI
from tests.conftest import html_de, ouvrir_app

APP = str(Path(__file__).resolve().parent.parent / "support_agent" / "ui" / "app.py")


# --- client ----------------------------------------------------------------------


def _client(gestion: Any) -> ClientAPI:
    return ClientAPI("http://api", jeton="k", transport=httpx.MockTransport(gestion))


def test_client_chat_envoie_seulement_les_champs_remplis() -> None:
    vus: list[httpx.Request] = []

    def gestion(req: httpx.Request) -> httpx.Response:
        vus.append(req)
        return httpx.Response(200, json={"conversation_id": "c1", "etat": "x"})

    c = _client(gestion)
    assert c.chat("VPN down")["conversation_id"] == "c1"
    assert json.loads(vus[0].content) == {"message": "VPN down"}
    assert vus[0].headers["Authorization"] == "Bearer k"
    c.chat(conversation_id="c1", action="resolu")
    assert json.loads(vus[1].content) == {"conversation_id": "c1", "action": "resolu"}


def test_client_sante() -> None:
    c = _client(lambda req: httpx.Response(200, json={"status": "ok"}))
    assert c.sante() == {"status": "ok"}


def test_client_erreurs() -> None:
    with pytest.raises(ErreurAPI, match="404 : conversation inconnue"):
        _client(lambda r: httpx.Response(404, json={"detail": "conversation inconnue"})).chat("x")
    with pytest.raises(ErreurAPI, match="500 : boom"):
        _client(lambda r: httpx.Response(500, text="boom")).chat("x")

    def panne(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refusé")

    with pytest.raises(ErreurAPI, match="injoignable"):
        _client(panne).chat("x")


# --- application Streamlit -------------------------------------------------------

REPONSES: dict[str | None, dict[str, Any]] = {
    None: {"conversation_id": "c1", "etat": "solution_proposee",
           "message": "Let's try this (KB-NET-01):\n1. Restart\n\nDid this solve your problem?",
           "prediction": {"categorie": "reseau", "confiance": 0.95, "priorite": "medium",
                          "critique": False},
           "tentative": 1, "actions": ["resolu", "non_resolu", "technicien"],
           "brouillon_ticket": None},
    "technicien": {"conversation_id": "c1", "etat": "escalade_proposee",
                   "message": "Sure, I can open a ticket for a technician.",
                   "prediction": {"categorie": "reseau", "confiance": 0.95, "priorite": "high",
                                  "critique": True},
                   "tentative": 1, "actions": ["confirmer_ticket", "annuler"],
                   "brouillon_ticket": {"categorie": "reseau", "priorite": "high",
                                        "groupe": "Network", "delai": "4 hours",
                                        "motif": "demande_utilisateur",
                                        "articles_essayes": ["KB-NET-01"],
                                        "description": "VPN drops"}},
    "confirmer_ticket": {"conversation_id": "c1", "etat": "ticket_cree",
                         "message": "Ticket INC-00001 is created for the Network team.",
                         "prediction": None, "tentative": 1, "actions": [],
                         "brouillon_ticket": None,
                         "ticket": {"id": "INC-00001", "groupe": "Network",
                                    "delai": "4 hours"}},
}

TICKET = {"id": "INC-00001", "statut": "ouvert", "critique": True, "priorite": "high",
          "groupe": "Network", "delai": "4 hours", "description": "VPN drops",
          "categorie": "reseau", "motif": "demande_utilisateur",
          "articles_essayes": ["KB-NET-01"], "cree_le": "2026-11-20T10:00:00+00:00",
          "maj_le": "2026-11-20T10:00:00+00:00", "note": "We are on it"}


@pytest.fixture
def faux_chat(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    appels: list[tuple[Any, ...]] = []

    def chat(self: ClientAPI, message: str | None = None, conversation_id: str | None = None,
             action: str | None = None) -> dict[str, Any]:
        appels.append((message, conversation_id, action))
        return REPONSES[action]

    monkeypatch.setattr(ClientAPI, "chat", chat)
    return appels


def test_app_conversation(faux_chat: list[tuple[Any, ...]]) -> None:
    at = ouvrir_app().run()
    assert "How can I help you today" in html_de(at)  # accueil avec suggestions
    at.chat_input[0].set_value("My VPN drops").run()
    assert faux_chat[0] == ("My VPN drops", None, None)
    page = html_de(at)
    assert '<div class="sa-bubble-user">My VPN drops</div>' in page  # bulle de l'employé
    assert '<span class="sa-kb">KB-NET-01</span>' in page  # carte solution
    assert "<li><div>Restart</div></li>" in page  # étape numérotée
    assert "Network" in page and "95%" in page and "Medium" in page  # ce que l'agent a compris
    boutons = [b.label for b in at.button]
    assert "Solved" in boutons and "Talk to a technician" in boutons

    next(b for b in at.button if b.label == "Talk to a technician").click().run()
    assert faux_chat[1] == (None, "c1", "technicien")
    page = html_de(at)
    assert "Ticket draft" in page and "You asked to talk to a technician" in page  # brouillon
    critique = '<span class="sa-ic" aria-hidden="true">warning</span>Critical</span>'
    assert f'<span class="sa-badge danger">{critique}' in page

    next(b for b in at.button if b.label == "Create ticket").click().run()
    assert faux_chat[2] == (None, "c1", "confirmer_ticket")
    assert '<div class="sa-ticket-id">INC-00001</div>' in html_de(at)  # ticket créé
    assert at.session_state["numero_ticket"] == "INC-00001"  # pré-rempli pour le suivi

    at.button(key="suivre").click().run()  # « Track this ticket »
    assert at.session_state["page"] == "suivi"
    assert at.text_input(key="numero_ticket").value == "INC-00001"

    at.session_state["page"] = "chat"
    at.run()
    at.button(key="nouvelle").click().run()
    assert at.session_state["tours"] == [] and "How can I help you today" in html_de(at)


def test_suggestion_envoie_le_message(faux_chat: list[tuple[Any, ...]]) -> None:
    at = ouvrir_app().run()
    at.button(key="suggestion-0").click().run()
    assert faux_chat[0] == ("My VPN keeps disconnecting every 10 minutes", None, None)


def test_app_suivi_ticket(monkeypatch: pytest.MonkeyPatch) -> None:
    def ticket(self: ClientAPI, ident: str) -> dict[str, Any]:
        if ident == "INC-00001":
            return TICKET
        raise ErreurAPI("Erreur 404 : ticket inconnu")

    monkeypatch.setattr(ClientAPI, "ticket", ticket)
    at = ouvrir_app(page="suivi").run()
    at.button(key="FormSubmitter:suivi-Track").click().run()  # champ vide : rien
    assert "Enter a ticket number" in html_de(at)
    at.text_input(key="numero_ticket").set_value("INC-00001")
    at.button(key="FormSubmitter:suivi-Track").click().run()
    page = html_de(at)
    assert '<div class="sa-ticket-id">INC-00001</div>' in page
    assert "sa-tl-step current" in page  # chronologie : Open est l'étape en cours
    assert "Network" in page and "4 hours" in page and "We are on it" in page
    assert "Critical incident: handled first." in page  # cas critique signalé
    at.text_input(key="numero_ticket").set_value("INC-00404")
    at.button(key="FormSubmitter:suivi-Track").click().run()
    assert "ticket inconnu" in at.error[0].value


def test_client_ticket() -> None:
    c = _client(lambda req: httpx.Response(200, json={"id": str(req.url.path)}))
    assert c.ticket("INC-00001") == {"id": "/tickets/INC-00001"}


def test_app_api_injoignable(monkeypatch: pytest.MonkeyPatch) -> None:
    def panne(self: ClientAPI, *a: Any, **kw: Any) -> dict[str, Any]:
        raise ErreurAPI("API injoignable (http://x)")

    monkeypatch.setattr(ClientAPI, "chat", panne)
    at = ouvrir_app().run()
    at.chat_input[0].set_value("hello").run()
    assert "API injoignable" in at.error[0].value
