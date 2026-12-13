"""LLM local détecté au lancement et interrupteur du technicien.

- OLLAMA_ACTIVE=auto (défaut) : au démarrage de l'API, le LLM est activé si Ollama répond ET
  si le modèle est téléchargé, sinon désactivé (articles et brouillon par règles) ;
- true / false forcent le choix, sans appel réseau ;
- un technicien l'active (après vérification) ou le désactive depuis l'application.
"""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from support_agent.api import main
from support_agent.rag.llm import ClientOllama
from support_agent.stockage import Conversations
from support_agent.tickets import Tickets
from support_agent.ui.client import ClientAPI, ErreurAPI
from tests.conftest import VRAI_ETAT_LLM, creer_app_test, html_de, ouvrir_app
from tests.test_chat import Bouchon


class Reglages:
    def __init__(self, ollama_active: bool | str = "auto") -> None:
        self.seuil_abstention, self.api_key = 0.5, ""
        self.ollama_active = ollama_active
        self.ollama_modele, self.ollama_url, self.ollama_delai = "qwen2.5:3b", "http://o:1", 5.0


def faux_ollama(modeles: list[str] | None) -> httpx.MockTransport:
    """Serveur Ollama simulé : None = injoignable ; sinon, la liste des modèles téléchargés."""
    def repondre(requete: httpx.Request) -> httpx.Response:
        if modeles is None:
            raise httpx.ConnectError("refusé", request=requete)
        if requete.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.40.19"})
        return httpx.Response(200, json={"models": [{"name": m} for m in modeles]})
    return httpx.MockTransport(repondre)


@pytest.fixture
def reglages(monkeypatch: pytest.MonkeyPatch) -> Reglages:
    r = Reglages()
    monkeypatch.setattr(main, "get_settings", lambda: r)
    monkeypatch.setattr("support_agent.rag.llm.get_settings", lambda: r)
    return r


def brancher(monkeypatch: pytest.MonkeyPatch, modeles: list[str] | None) -> list[float]:
    """La sonde parle au faux serveur ; renvoie les délais utilisés (sonde courte)."""
    delais: list[float] = []

    def client(delai: float | None = None) -> ClientOllama:
        delais.append(delai or 0)
        return ClientOllama(transport=faux_ollama(modeles), delai=delai)

    monkeypatch.setattr(main, "ClientOllama", client)
    return delais


@pytest.mark.parametrize(("modeles", "actif", "raison"), [
    (["qwen2.5:3b", "llama3:latest"], True, "qwen2.5:3b ready"),
    (["llama3:latest"], False, "ollama pull qwen2.5:3b"),
    (None, False, "not reachable"),
])
def test_sonde(monkeypatch: pytest.MonkeyPatch, reglages: Reglages, modeles: list[str] | None,
               actif: bool, raison: str) -> None:
    delais = brancher(monkeypatch, modeles)
    ok, texte = main.sonder_llm()
    assert ok is actif and raison in texte
    assert delais == [main.DELAI_SONDE]  # le démarrage n'attend pas 120 s


def test_auto_active_si_modele_present(monkeypatch: pytest.MonkeyPatch, reglages: Reglages,
                                       capsys: pytest.CaptureFixture[str]) -> None:
    brancher(monkeypatch, ["qwen2.5:3b"])
    svc = main.Services(Bouchon(), Conversations(None), Tickets(None))
    assert svc.llm_connu is None  # rien décidé avant le 1er usage / le démarrage
    assert svc.llm_actif is True and svc.extracteur is not None
    assert "LLM local : on (qwen2.5:3b ready" in capsys.readouterr().out  # console de l'exe


def test_auto_desactive_sans_ollama(monkeypatch: pytest.MonkeyPatch, reglages: Reglages,
                                    capsys: pytest.CaptureFixture[str]) -> None:
    brancher(monkeypatch, None)
    svc = main.Services(Bouchon(), Conversations(None), Tickets(None))
    assert svc.llm_actif is False and svc.extracteur is None and svc.generateur is None
    assert "LLM local : off (Ollama not reachable" in capsys.readouterr().out


@pytest.mark.parametrize("force", [True, False])
def test_choix_force_sans_appel(monkeypatch: pytest.MonkeyPatch, reglages: Reglages,
                                force: bool) -> None:
    reglages.ollama_active = force
    delais = brancher(monkeypatch, ["qwen2.5:3b"])
    svc = main.Services(Bouchon(), Conversations(None), Tickets(None))
    assert svc.llm_actif is force and svc.llm_raison == f"OLLAMA_ACTIVE={str(force).lower()}"
    assert delais == []  # choix forcé : aucune sonde (les clients sont créés à l'usage)


def test_changer_depuis_l_application(monkeypatch: pytest.MonkeyPatch,
                                      reglages: Reglages) -> None:
    reglages.ollama_active = False
    modeles: list[str] | None = None
    monkeypatch.setattr(main, "ClientOllama", lambda delai=None: ClientOllama(
        transport=faux_ollama(modeles), delai=delai))
    svc = main.Services(Bouchon(), Conversations(None), Tickets(None))
    assert svc.llm_actif is False
    with pytest.raises(main.HTTPException) as e:  # Ollama arrêté : refus, reste éteint
        svc.changer_llm(True)
    assert e.value.status_code == 503 and svc.llm_actif is False
    modeles = ["qwen2.5:3b"]
    svc.changer_llm(True)
    assert svc.llm_actif is True and svc.extracteur is not None
    svc.changer_llm(False)
    assert svc.llm_actif is False and svc.extracteur is None  # retour aux règles
    assert svc.llm_raison == "turned off in the application"


def test_api_llm(monkeypatch: pytest.MonkeyPatch, reglages: Reglages) -> None:
    brancher(monkeypatch, None)
    conversations, tickets = Conversations(None), Tickets(None)
    tech = TestClient(creer_app_test(Bouchon(), conversations, tickets))
    with tech:  # démarrage : décision en arrière-plan, visible dans /health
        for _ in range(50):
            if tech.get("/health").json()["llm"] is not None:
                break
        assert tech.get("/health").json()["llm"] is False
    etat = tech.get("/llm").json()
    assert etat == {"actif": False, "modele": "qwen2.5:3b", "reponses": False,
                    "raison": "Ollama not reachable at http://o:1"}
    r = tech.put("/llm", json={"actif": True})
    assert r.status_code == 503 and "not reachable" in r.json()["detail"]
    brancher(monkeypatch, ["qwen2.5:3b"])
    actif = tech.put("/llm", json={"actif": True}).json()
    assert actif["actif"] is True and actif["reponses"] is False  # pas de base vectorielle
    assert tech.put("/llm", json={"actif": False}).json()["actif"] is False
    assert tech.put("/llm", json={"actif": "oui"}).status_code == 422


def test_api_llm_employe(monkeypatch: pytest.MonkeyPatch, reglages: Reglages) -> None:
    reglages.ollama_active = False
    emp = TestClient(creer_app_test(Bouchon(), Conversations(None), Tickets(None),
                                    role="employe", nom="alice"))
    assert emp.get("/llm").json()["actif"] is False  # lecture permise
    assert emp.put("/llm", json={"actif": True}).status_code == 403  # bouton : technicien


# --- interface ------------------------------------------------------------------------------


def test_interrupteur_du_technicien(monkeypatch: pytest.MonkeyPatch) -> None:
    appels: list[bool] = []

    def changer(self: ClientAPI, actif: bool) -> dict[str, Any]:
        appels.append(actif)
        return {"actif": actif, "modele": "qwen2.5:3b", "raison": "qwen2.5:3b ready (x)"}

    monkeypatch.setattr(ClientAPI, "changer_llm", changer)
    at = ouvrir_app("technicien").run()
    interrupteur = at.sidebar.toggle(key="llm-actif")
    assert interrupteur.value is False and "qwen2.5:3b" in interrupteur.label
    assert "OLLAMA_ACTIVE=false" in html_de(at)
    interrupteur.set_value(True).run()
    assert appels == [True] and at.sidebar.toggle(key="llm-actif").value is True
    assert "qwen2.5:3b ready" in html_de(at)


def test_interrupteur_refus(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuser(self: ClientAPI, actif: bool) -> dict[str, Any]:
        raise ErreurAPI("Erreur 503 : Ollama not reachable at http://localhost:11434")

    monkeypatch.setattr(ClientAPI, "changer_llm", refuser)
    at = ouvrir_app("technicien").run()
    at.sidebar.toggle(key="llm-actif").set_value(True).run()
    assert at.sidebar.toggle(key="llm-actif").value is False  # revenu à l'état réel
    assert "not reachable" in html_de(at)


def test_pas_d_interrupteur_pour_l_employe() -> None:
    at = ouvrir_app("employe").run()
    assert not [t for t in at.sidebar.toggle if t.key == "llm-actif"]


def test_interrupteur_session_expiree(monkeypatch: pytest.MonkeyPatch) -> None:
    from support_agent.ui.client import ErreurAuthentification

    def expire(self: ClientAPI, actif: bool) -> dict[str, Any]:
        raise ErreurAuthentification("Erreur 401 : session expirée")

    monkeypatch.setattr(ClientAPI, "changer_llm", expire)
    at = ouvrir_app("technicien").run()
    at.sidebar.toggle(key="llm-actif").set_value(True).run()
    assert "jeton" not in at.session_state  # retour à l'écran de connexion


def test_interrupteur_absent_si_api_injoignable(monkeypatch: pytest.MonkeyPatch) -> None:
    def injoignable(self: ClientAPI) -> dict[str, Any]:
        raise ErreurAPI("API injoignable")

    monkeypatch.setattr(ClientAPI, "etat_llm", injoignable)
    at = ouvrir_app("technicien").run()
    assert not [t for t in at.sidebar.toggle if t.key == "llm-actif"]


def test_client_http_llm(monkeypatch: pytest.MonkeyPatch) -> None:
    # conftest remplace etat_llm pour toute l'interface : on reprend la vraie méthode
    monkeypatch.setattr(ClientAPI, "etat_llm", VRAI_ETAT_LLM)
    vus: list[tuple[str, bytes]] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        vus.append((f"{requete.method} {requete.url.path}", requete.content))
        return httpx.Response(200, json={"actif": True, "modele": "m", "raison": "r"})

    c = ClientAPI("http://api", "jeton", transport=httpx.MockTransport(repondre))
    assert c.etat_llm()["actif"] is True and c.changer_llm(False)["modele"] == "m"
    assert vus == [("GET /llm", b""), ("PUT /llm", b'{"actif":false}')]


def test_extracteur_fourni_toujours_utilise(reglages: Reglages) -> None:
    reglages.ollama_active = False

    def extracteur(description: str) -> dict[str, Any]:
        return {}

    svc = main.Services(Bouchon(), Conversations(None), Tickets(None), extracteur=extracteur)
    assert svc.extracteur is extracteur  # tests : fourni à la création, LLM éteint ou non


def test_reponses_si_base_prete(monkeypatch: pytest.MonkeyPatch, reglages: Reglages) -> None:
    from tests.test_generation import REPONSE, FauxGenerateur

    reglages.ollama_active = True
    tech = TestClient(creer_app_test(Bouchon(), Conversations(None), Tickets(None),
                                     generateur=FauxGenerateur(REPONSE)))
    assert tech.get("/llm").json()["reponses"] is True


def test_message_base_vectorielle_absente(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ClientAPI, "etat_llm", lambda self: {
        "actif": True, "modele": "qwen2.5:3b", "raison": "qwen2.5:3b ready (x)",
        "reponses": False})
    html = html_de(ouvrir_app("technicien").run())
    assert "Vector base not available" in html and "ticket drafts only" in html
    monkeypatch.setattr(ClientAPI, "etat_llm", lambda self: {
        "actif": True, "modele": "qwen2.5:3b", "raison": "ready", "reponses": True})
    assert "Vector base not available" not in html_de(ouvrir_app("technicien").run())


@pytest.mark.parametrize(("groupe", "texte"), [
    ("Security team", "the Security team"), ("Network", "the Network team"),
    ("Service desk N1 (triage)", "Service desk N1 (triage)")])
def test_nom_equipe(groupe: str, texte: str) -> None:
    """Message de ticket créé : plus de « Security team team » (vu dans l'exe 1.1.0)."""
    from support_agent.conversation import nom_equipe

    assert nom_equipe(groupe) == texte
