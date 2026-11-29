"""Tests de T9 : /feedback, /stats, statistiques après redémarrage, onglet Statistics.

Critère de fin de T9 : /stats renvoie les compteurs par catégorie ; l'onglet les affiche
après 3 tickets créés.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from support_agent.api.main import creer_app
from support_agent.avis import Avis, AvisEmployes
from support_agent.conversation import Conversation, Etat, Moteur
from support_agent.statistiques import calculer
from support_agent.stockage import Conversations
from support_agent.tickets import Tickets
from support_agent.ui import statistiques as ui_stats
from support_agent.ui.client import ClientAPI, ErreurAPI
from tests.test_chat import Bouchon, Reglages
from tests.test_ui import APP


@pytest.fixture
def dossier(tmp_path: Path) -> Path:
    return tmp_path / "tickets"


def _app(dossier: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setattr("support_agent.api.main.get_settings", lambda: Reglages())
    return TestClient(creer_app(Bouchon(), Conversations(dossier / "conversations.jsonl"),
                                Tickets(dossier / "tickets.jsonl"),
                                AvisEmployes(dossier / "avis.jsonl")))


def _chat(c: TestClient, **corps: Any) -> dict[str, Any]:
    r = c.post("/chat", json=corps)
    assert r.status_code == 200, r.text
    donnees: dict[str, Any] = r.json()
    return donnees


def _scenario(c: TestClient) -> dict[str, str]:
    """3 tickets (2 sécurité, 1 réseau), 1 résolu, 1 hors sujet, 1 escalade refusée."""
    ids: dict[str, str] = {}
    for nom, msg in [("phishing1", "I clicked a phishing link"),
                     ("phishing2", "I clicked a link in a phishing email")]:
        ids[nom] = _chat(c, message=msg)["conversation_id"]
        _chat(c, conversation_id=ids[nom], action="confirmer_ticket")
    ids["vpn"] = _chat(c, message="My VPN keeps disconnecting")["conversation_id"]
    _chat(c, conversation_id=ids["vpn"], action="technicien")
    _chat(c, conversation_id=ids["vpn"], action="confirmer_ticket")
    ids["resolu"] = _chat(c, message="The printer is jammed")["conversation_id"]
    _chat(c, conversation_id=ids["resolu"], action="resolu")
    ids["meteo"] = _chat(c, message="What's the weather?")["conversation_id"]
    ids["refus"] = _chat(c, message="My VPN drops again")["conversation_id"]
    _chat(c, conversation_id=ids["refus"], action="technicien")
    _chat(c, conversation_id=ids["refus"], action="annuler")
    return ids


# --- /stats ----------------------------------------------------------------------------


def test_stats_apres_3_tickets(dossier: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    c = _app(dossier, monkeypatch)
    _scenario(c)
    s = c.get("/stats").json()
    tk = s["tickets"]
    assert tk["total"] == 3 and tk["critiques"] == 2
    assert tk["par_categorie"]["securite"] == 2 and tk["par_categorie"]["reseau"] == 1
    assert tk["par_categorie"]["facturation"] == 0  # toutes les catégories, zéros compris
    assert tk["par_priorite"]["high"] == 2 and tk["par_statut"]["ouvert"] == 3
    assert tk["par_groupe"] == {"Network": 1, "Security team": 2}
    assert s["conversations"]["total"] == 6 and s["conversations"]["hors_sujet"] == 1
    assert s["incidents_par_categorie"]["materiel"] == 1
    # terminés : 3 tickets + 1 résolu + 1 refus ; résolus par l'agent : 1
    assert s["resolution"] == {"termines": 5, "resolus_par_agent": 1, "taux": 0.2}


def test_stats_vides(dossier: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    s = _app(dossier, monkeypatch).get("/stats").json()
    assert s["tickets"]["total"] == 0 and s["resolution"]["taux"] is None
    assert s["avis"]["taux_utiles"] is None


# --- /feedback -------------------------------------------------------------------------


def test_feedback(dossier: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    c = _app(dossier, monkeypatch)
    ids = _scenario(c)
    r = c.post("/feedback", json={"conversation_id": ids["resolu"], "utile": True,
                                  "commentaire": "  Quick and clear  "})
    assert r.status_code == 201
    assert r.json()["etat"] == "resolue" and r.json()["commentaire"] == "Quick and clear"
    c.post("/feedback", json={"conversation_id": ids["vpn"], "utile": False})
    c.post("/feedback", json={"conversation_id": ids["vpn"], "utile": True,
                              "commentaire": "Fixed by IT"})  # remplace le 1er avis
    av = c.get("/stats").json()["avis"]
    assert av["total"] == 2 and av["utiles"] == 2 and av["taux_utiles"] == 1.0
    assert [a["commentaire"] for a in av["derniers_commentaires"]] == [
        "Fixed by IT", "Quick and clear"]


def test_feedback_erreurs(dossier: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    c = _app(dossier, monkeypatch)
    assert c.post("/feedback", json={"conversation_id": "x", "utile": True}).status_code == 404
    assert c.post("/feedback", json={"utile": True}).status_code == 422
    assert c.post("/feedback", json={"conversation_id": "x", "utile": True,
                                     "commentaire": "a" * 1001}).status_code == 422


def test_feedback_conversation_vide(dossier: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    c = _app(dossier, monkeypatch)
    conv = c.app.state.services.conversations.nouvelle()  # type: ignore[attr-defined]
    r = c.post("/feedback", json={"conversation_id": conv.id, "utile": True})
    assert r.status_code == 409


# --- persistance -----------------------------------------------------------------------


def test_stats_survivent_au_redemarrage(dossier: Path, monkeypatch: pytest.MonkeyPatch
                                        ) -> None:
    c = _app(dossier, monkeypatch)
    ids = _scenario(c)
    c.post("/feedback", json={"conversation_id": ids["resolu"], "utile": True})
    avant = c.get("/stats").json()
    apres = _app(dossier, monkeypatch).get("/stats").json()  # nouvelle API, mêmes fichiers
    assert apres == avant


def test_conversation_reprise_apres_redemarrage(tmp_path: Path) -> None:
    journal = tmp_path / "c.jsonl"
    s = Conversations(journal)
    conv = s.nouvelle()
    Moteur(Bouchon(), Tickets(None)).repondre(conv, "My VPN keeps disconnecting")
    s.enregistrer(conv)
    relue = Conversations(journal).obtenir(conv.id)
    assert relue is not None and relue.etat == Etat.SOLUTION_PROPOSEE
    assert relue.articles_proposes == ["KB-NET-01"]
    assert relue.historique[0].role == "utilisateur"
    suite = Moteur(Bouchon(), Tickets(None)).repondre(relue, action=None, message="no")
    assert suite.article is not None and suite.article["id"] == "KB-NET-03"  # essai 2


def test_depuis_dict_ignore_les_champs_inconnus() -> None:
    d = Conversation().en_dict() | {"champ_futur": 1, "motif_escalade": "cas_critique"}
    assert Conversation.depuis_dict(d).motif_escalade == "cas_critique"


def test_avis_relus(tmp_path: Path) -> None:
    f = tmp_path / "a.jsonl"
    AvisEmployes(f).ajouter(Avis("c1", True, "ok"))
    AvisEmployes(f).ajouter(Avis("c1", False))
    relus = AvisEmployes(f)
    assert len(relus) == 1 and relus.tous()[0].utile is False


def test_calculer_ignore_le_hors_sujet_dans_le_taux() -> None:
    hs = Conversation(etat=Etat.HORS_SUJET, prediction={"categorie": "hors_sujet"})
    ok = Conversation(etat=Etat.RESOLUE, prediction={"categorie": "reseau"})
    en_cours = Conversation(etat=Etat.SOLUTION_PROPOSEE, prediction={"categorie": "logiciel"})
    s = calculer([hs, ok, en_cours], [], [])
    assert s["resolution"]["taux"] == 1.0 and s["conversations"]["en_cours"] == 1


# --- interface -------------------------------------------------------------------------


def _stats_de_test(dossier: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    c = _app(dossier, monkeypatch)
    ids = _scenario(c)
    c.post("/feedback", json={"conversation_id": ids["resolu"], "utile": True,
                              "commentaire": "Great"})
    donnees: dict[str, Any] = c.get("/stats").json()
    return donnees


def test_onglet_statistiques(dossier: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stats = _stats_de_test(dossier, monkeypatch)
    monkeypatch.setattr(ClientAPI, "stats", lambda self: stats)
    at = AppTest.from_file(APP, default_timeout=30).run()
    tuiles = {m.label: m.value for m in at.tabs[3].metric}
    assert tuiles["Tickets"] == "3" and tuiles["Solved by the agent"] == "20%"
    assert tuiles["Helpful answers"] == "100%" and tuiles["Conversations"] == "6"
    assert len(at.get("vega_lite_chart")) == 3  # tickets, incidents, priorité
    assert any("Great" in m.value for m in at.markdown)
    tableau = at.dataframe[-1].value
    assert {"Tickets", "Incidents"} <= set(tableau["Table"])


def test_barres() -> None:
    assert ui_stats.barres({"reseau": 0}, "X") is None
    graphique = ui_stats.barres({"reseau": 1, "securite": 3}, "Tickets by category")
    assert graphique is not None
    spec = graphique.to_dict()
    ordre = spec["layer"][0]["encoding"]["y"]["sort"]
    assert ordre == ["Security", "Network"]  # la plus grande en haut
    assert spec["layer"][0]["mark"]["color"] == ui_stats.COULEUR["light"]


def test_onglet_statistiques_vide_et_erreur(monkeypatch: pytest.MonkeyPatch) -> None:
    at = AppTest.from_file(APP, default_timeout=30).run()  # statistiques vides (conftest)
    assert any("no data yet" in i.value for i in at.info)

    def panne(self: ClientAPI) -> dict[str, Any]:
        raise ErreurAPI("API injoignable (http://x)")

    monkeypatch.setattr(ClientAPI, "stats", panne)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert any("API injoignable" in e.value for e in at.error)


def test_rafraichir(monkeypatch: pytest.MonkeyPatch) -> None:
    appels: list[int] = []

    def stats(self: ClientAPI) -> dict[str, Any]:
        appels.append(1)
        return calculer([], [], [])

    monkeypatch.setattr(ClientAPI, "stats", stats)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.run()  # pas de nouvel appel : les statistiques sont gardées dans la session
    assert len(appels) == 1
    at.button(key="stats-rafraichir").click().run()
    assert len(appels) == 2


def test_avis_dans_le_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    envoyes: list[tuple[Any, ...]] = []
    resolu: dict[str, Any] = {
        "conversation_id": "c1", "etat": "resolue", "message": "Great, solved.",
        "prediction": {"categorie": "reseau", "confiance": 0.9, "priorite": "medium",
                       "critique": False}, "tentative": 1, "actions": [],
        "brouillon_ticket": None}

    def feedback(self: ClientAPI, cid: str, utile: bool, commentaire: str = ""
                 ) -> dict[str, Any]:
        envoyes.append((cid, utile, commentaire))
        return {}

    monkeypatch.setattr(ClientAPI, "chat", lambda self, *a, **kw: resolu)
    monkeypatch.setattr(ClientAPI, "feedback", feedback)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("My VPN drops").run()
    at.text_input(key="commentaire-c1").set_value("Very fast")
    at.button(key="avis-oui-c1").click().run()
    assert envoyes == [("c1", True, "Very fast")]
    assert any("Thank you for your feedback" in c.value for c in at.caption)


def test_avis_dans_le_chat_erreur(monkeypatch: pytest.MonkeyPatch) -> None:
    resolu: dict[str, Any] = {
        "conversation_id": "c2", "etat": "ticket_cree", "message": "Ticket created.",
        "prediction": None, "tentative": 0, "actions": [], "brouillon_ticket": None,
        "ticket": {"id": "INC-00001", "groupe": "Network", "delai": "4 hours"}}

    def panne(self: ClientAPI, *a: Any, **kw: Any) -> dict[str, Any]:
        raise ErreurAPI("Erreur 404 : conversation inconnue")

    monkeypatch.setattr(ClientAPI, "chat", lambda self, *a, **kw: resolu)
    monkeypatch.setattr(ClientAPI, "feedback", panne)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.chat_input[0].set_value("hello").run()
    at.button(key="avis-non-c2").click().run()
    assert any("conversation inconnue" in e.value for e in at.error)


def test_client_stats_et_feedback() -> None:
    import httpx

    vus: list[httpx.Request] = []

    def gestion(req: httpx.Request) -> httpx.Response:
        vus.append(req)
        return httpx.Response(200, json={})

    c = ClientAPI("http://api", cle="", transport=httpx.MockTransport(gestion))
    c.feedback("c1", False, "slow")
    assert vus[0].url.path == "/feedback" and b'"utile":false' in vus[0].content.replace(
        b" ", b"")


def test_hauteur_reserve_le_titre() -> None:
    """Streamlit ajuste le graphique à sa hauteur titre compris (vu dans le navigateur)."""
    for n in (1, 3, 9):
        g = ui_stats.barres({f"c{i}": i + 1 for i in range(n)}, "t")
        assert g is not None
        assert g.to_dict()["height"] == ui_stats.HAUTEUR_TITRE + ui_stats.HAUTEUR_BARRE * n
