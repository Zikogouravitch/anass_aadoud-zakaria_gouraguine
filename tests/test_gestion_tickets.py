"""Tests de T24 : gestion des tickets (cycle de vie, assignation, historique, réouverture,
délais, export), brouillon en sortie structurée, routes de l'API et pages de l'interface."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from support_agent import extraction, statistiques
from support_agent.conversation import Action, Conversation, Moteur
from support_agent.extraction import FaitsTicket
from support_agent.rag.llm import LLMIndisponible, SortieInvalide
from support_agent.stockage import Conversations
from support_agent.tickets import (
    ActionRefusee,
    Statut,
    Ticket,
    Tickets,
    echeance,
    exporter_csv,
)
from support_agent.ui import composants as ui
from support_agent.ui.client import ClientAPI, ErreurAPI, ErreurAuthentification
from tests.conftest import creer_app_test, html_de, ouvrir_app
from tests.test_chat import Bouchon, Reglages

LUNDI = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)  # lundi 7 décembre 2026, 10 h


def _brouillon(**kw: Any) -> dict[str, Any]:
    b: dict[str, Any] = {"conversation_id": "c1", "categorie": "reseau",
                         "categorie_probable": "reseau", "priorite": "medium",
                         "critique": False, "motif": "non_resolu_apres_essais",
                         "description": "My VPN drops", "articles_essayes": ["KB-NET-01"],
                         "tentatives": 2, "auteur": "alice"}
    b.update(kw)
    return b


@pytest.fixture
def stock(tmp_path: Path) -> Tickets:
    return Tickets(tmp_path / "tickets.jsonl")


# --- échéances -----------------------------------------------------------------------------


def test_echeances() -> None:
    assert echeance(LUNDI.isoformat(), "high") == "2026-12-07T14:00:00+00:00"  # 4 heures
    assert echeance(LUNDI.isoformat(), "medium") == "2026-12-08T10:00:00+00:00"
    assert echeance(LUNDI.isoformat(), "low") == "2026-12-10T10:00:00+00:00"
    vendredi = (LUNDI + timedelta(days=4)).isoformat()
    assert echeance(vendredi, "medium") == "2026-12-14T10:00:00+00:00"  # week-end sauté
    assert echeance(vendredi, "inconnue") == echeance(vendredi, "medium")
    assert echeance("2026-12-07T10:00:00", "high") == "2026-12-07T14:00:00+00:00"  # sans fuseau


# --- cycle de vie --------------------------------------------------------------------------


def test_creation_avec_historique_et_echeance(stock: Tickets) -> None:
    t = stock.creer(_brouillon(resume="VPN drops", details={"appareil": "laptop"}))
    assert t.historique[0]["action"] == "creation" and t.historique[0]["auteur"] == "alice"
    assert t.echeance == echeance(t.cree_le, "medium")
    assert (t.resume, t.details, t.assigne) == ("VPN drops", {"appareil": "laptop"}, "")


def test_transitions(stock: Tickets) -> None:
    stock.creer(_brouillon())
    with pytest.raises(ActionRefusee, match="déjà"):
        stock.changer_statut("INC-00001", Statut.OUVERT)
    t = stock.changer_statut("INC-00001", Statut.EN_COURS, auteur="bob")
    assert t is not None and t.pris_en_charge_le and not t.resolu_le
    with pytest.raises(ActionRefusee, match="note est obligatoire"):
        stock.changer_statut("INC-00001", Statut.RESOLU, "  ")
    t = stock.changer_statut("INC-00001", Statut.RESOLU, "Profile reset", "bob")
    assert t is not None and t.resolu_le and t.note == "Profile reset"
    with pytest.raises(ActionRefusee, match="interdit"):
        stock.changer_statut("INC-00001", Statut.OUVERT, "x")  # l'employé rouvre, pas PATCH
    stock.changer_statut("INC-00001", Statut.FERME, "Confirmed by phone", "bob")
    with pytest.raises(ActionRefusee, match="définitif"):
        stock.changer_statut("INC-00001", Statut.EN_COURS)
    final = stock.obtenir("INC-00001")
    assert final is not None
    actions = [(e["action"], e["de"], e["vers"]) for e in final.historique]
    assert actions == [("creation", "", "ouvert"), ("statut", "ouvert", "en_cours"),
                       ("statut", "en_cours", "resolu"), ("statut", "resolu", "ferme")]


def test_note_seule_et_resolution_directe(stock: Tickets) -> None:
    stock.creer(_brouillon())
    t = stock.changer_statut("INC-00001", Statut.OUVERT, "Waiting for the user", "bob")
    assert t is not None and t.note == "Waiting for the user"
    assert t.historique[-1]["action"] == "note"
    t = stock.changer_statut("INC-00001", Statut.RESOLU, "Fixed on the phone", "bob")
    assert t is not None and t.pris_en_charge_le == t.resolu_le  # pris et résolu d'un coup


def test_assigner_et_commenter(stock: Tickets) -> None:
    stock.creer(_brouillon())
    assert stock.assigner("INC-00404", "bob") is None
    t = stock.assigner("INC-00001", " bob ", "bob")
    assert t is not None and t.assigne == "bob"
    assert stock.assigner("INC-00001", "bob") is t and len(t.historique) == 2  # inchangé
    stock.assigner("INC-00001", "", "chef")  # remis dans la file
    dernier = t.historique[-1]
    assert (dernier["action"], dernier["de"], dernier["vers"]) == ("assignation", "bob", "")
    t = stock.commenter("INC-00001", "  Any news?  ", "alice")
    assert t is not None and t.historique[-1]["texte"] == "Any news?"
    assert stock.commenter("INC-00404", "x", "alice") is None
    for mauvais, message in (("   ", "vide"), ("x" * 1001, "trop long")):
        with pytest.raises(ActionRefusee, match=message):
            stock.commenter("INC-00001", mauvais, "alice")
    stock.changer_statut("INC-00001", Statut.FERME, "duplicate")
    with pytest.raises(ActionRefusee, match="fermé"):
        stock.commenter("INC-00001", "hello", "alice")
    with pytest.raises(ActionRefusee, match="fermé"):
        stock.assigner("INC-00001", "bob")


def test_rouvrir(stock: Tickets) -> None:
    stock.creer(_brouillon())
    with pytest.raises(ActionRefusee, match="7 jours"):
        stock.rouvrir("INC-00001", "still broken", "alice")  # pas résolu
    stock.changer_statut("INC-00001", Statut.RESOLU, "fixed")
    with pytest.raises(ActionRefusee, match="pourquoi"):
        stock.rouvrir("INC-00001", "  ", "alice")
    assert stock.rouvrir("INC-00404", "x", "alice") is None
    t = stock.obtenir("INC-00001")
    assert t is not None
    tard = datetime.fromisoformat(t.resolu_le) + timedelta(days=8)
    with pytest.raises(ActionRefusee, match="7 jours"):
        stock.rouvrir("INC-00001", "again", "alice", a=tard)
    t = stock.rouvrir("INC-00001", "It drops again", "alice",
                      a=datetime.fromisoformat(t.resolu_le) + timedelta(days=2))
    assert t is not None and t.statut == Statut.OUVERT
    assert t.historique[-1]["action"] == "reouverture" and t.historique[-1]["texte"] == \
        "It drops again"


def test_relecture_et_anciens_tickets(tmp_path: Path) -> None:
    f = tmp_path / "t.jsonl"
    s = Tickets(f)
    s.creer(_brouillon())
    s.assigner("INC-00001", "bob", "bob")
    s.commenter("INC-00001", "on it", "bob")
    relu = Tickets(f).obtenir("INC-00001")
    assert relu is not None and relu.assigne == "bob" and len(relu.historique) == 3
    # ligne écrite avant T24 (sans les nouveaux champs), et un champ inconnu ignoré
    ancien = {k: v for k, v in relu.en_dict().items()
              if k not in {"assigne", "echeance", "historique", "resume", "details",
                           "pris_en_charge_le", "resolu_le"}}
    f.write_text(json.dumps({**ancien, "id": "INC-00009", "futur": 1}) + "\n", encoding="utf-8")
    vieux = Tickets(f).obtenir("INC-00009")
    assert vieux is not None and vieux.echeance and vieux.historique == []


# --- délais, filtres, export ------------------------------------------------------------------


def _ticket(**kw: Any) -> Ticket:
    base: dict[str, Any] = {"id": "INC-00001", "conversation_id": "c", "categorie": "reseau",
                            "categorie_probable": None, "priorite": "high", "critique": False,
                            "groupe": "Network", "delai": "4 hours", "motif": None,
                            "description": "VPN", "articles_essayes": [], "tentatives": 0,
                            "cree_le": LUNDI.isoformat()}
    base.update(kw)
    return Ticket(**base)


def test_retard_sla_et_duree() -> None:
    t = _ticket()
    assert not t.en_retard(LUNDI + timedelta(hours=3))
    assert t.en_retard(LUNDI + timedelta(hours=5))
    assert t.sla_respecte() is None and t.duree_resolution_h() is None
    t.statut, t.pris_en_charge_le = Statut.EN_COURS, (LUNDI + timedelta(hours=5)).isoformat()
    assert not t.en_retard(LUNDI + timedelta(hours=6))  # pris en charge : plus en retard
    assert t.sla_respecte() is False
    t.resolu_le = (LUNDI + timedelta(hours=9)).isoformat()
    assert t.duree_resolution_h() == 9.0
    assert _ticket(pris_en_charge_le=LUNDI.isoformat()).sla_respecte() is True


def test_filtres(stock: Tickets) -> None:
    stock.creer(_brouillon(conversation_id="a", auteur="alice"))
    stock.creer(_brouillon(conversation_id="b", auteur="carol", priorite="high"))
    stock.assigner("INC-00002", "bob")
    assert [t.id for t in stock.lister(assigne="bob")] == ["INC-00002"]
    assert [t.id for t in stock.lister(assigne="")] == ["INC-00001"]
    assert [t.id for t in stock.lister(auteur="alice")] == ["INC-00001"]
    plus_tard = datetime.now(UTC) + timedelta(hours=5)  # le ticket high a dépassé 4 h
    assert [t.id for t in stock.lister(en_retard=True, a=plus_tard)] == ["INC-00002"]
    assert [t.id for t in stock.lister(en_retard=False, a=plus_tard)] == ["INC-00001"]


def test_export_csv() -> None:
    t = _ticket(resume="=HYPERLINK(\"http://x\")", description="-2+3", assigne="bob")
    t.resolu_le = (LUNDI + timedelta(hours=2)).isoformat()
    contenu = exporter_csv([t], a=LUNDI)
    assert contenu.startswith("﻿".encode())  # Excel : UTF-8 reconnu
    lignes = list(csv.DictReader(io.StringIO(contenu.decode("utf-8-sig"))))
    assert lignes[0]["id"] == "INC-00001" and lignes[0]["assigne"] == "bob"
    assert lignes[0]["resume"].startswith("'=") and lignes[0]["description"] == "'-2+3"
    assert lignes[0]["duree_resolution_h"] == "2.0" and lignes[0]["en_retard"] == "False"


def test_statistiques_de_gestion() -> None:
    a = _ticket(id="INC-00001")  # ouvert, en retard à LUNDI + 5 h
    b = _ticket(id="INC-00002", statut=Statut.RESOLU, assigne="bob",
                pris_en_charge_le=(LUNDI + timedelta(hours=1)).isoformat(),
                resolu_le=(LUNDI + timedelta(hours=3)).isoformat())
    c = _ticket(id="INC-00003", statut=Statut.EN_COURS, assigne="bob",
                pris_en_charge_le=(LUNDI + timedelta(hours=6)).isoformat(),
                historique=[{"action": "reouverture"}])
    g = statistiques.gestion_tickets([a, b, c], a=LUNDI + timedelta(hours=5))
    assert (g["actifs"], g["en_retard"], g["non_assignes"]) == (2, 1, 1)
    assert g["par_assigne"] == {"bob": 1, "—": 1}
    assert g["sla"] == {"pris_en_charge": 2, "dans_les_delais": 1, "taux": 0.5}
    assert g["resolution_moyenne_h"] == 3.0 and g["rouverts"] == 1
    vide = statistiques.gestion_tickets([])
    assert vide["sla"]["taux"] is None and vide["resolution_moyenne_h"] is None


# --- extraction structurée --------------------------------------------------------------------

TEXTE = ("Since Monday my laptop shows error 0x80070005 when I install Teams. "
         "I already restarted the laptop.")


class FauxLLM:
    def __init__(self, reponse: FaitsTicket | Exception) -> None:
        self.reponse = reponse
        self.appels: list[list[dict[str, str]]] = []

    def structure(self, messages: list[dict[str, str]], modele: type[FaitsTicket],
                  essais: int = 2) -> FaitsTicket:
        self.appels.append(messages)
        if isinstance(self.reponse, Exception):
            raise self.reponse
        return self.reponse


def test_resume_par_regles() -> None:
    assert extraction.resume_par_regles(TEXTE) == ("Since Monday my laptop shows error "
                                                    "0x80070005 when I install Teams.")
    long = "word " * 40
    assert len(extraction.resume_par_regles(long)) == 100
    assert extraction.resume_par_regles("") == ""


def test_extraction_garde_les_faits_verifiables() -> None:
    faits = FaitsTicket(resume="Teams install fails with 0x80070005", appareil="laptop",
                        message_erreur="0x80070005", depuis="Monday",
                        personnes_touchees="moi",
                        deja_essaye=["restarted the laptop", "reinstalled Windows"])
    llm = FauxLLM(faits)
    r = extraction.extraire(TEXTE, llm)
    assert r["source"] == "llm" and r["resume"] == "Teams install fails with 0x80070005"
    assert r["details"] == {"appareil": "laptop", "message_erreur": "0x80070005",
                            "depuis": "Monday", "personnes_touchees": "moi",
                            "deja_essaye": ["restarted the laptop"]}  # rien d'inventé
    assert llm.appels[0][0]["role"] == "system" and llm.appels[0][1]["content"] == TEXTE


def test_extraction_retire_l_invention() -> None:
    faits = FaitsTicket(resume=(TEXTE + " " + TEXTE)[:150], message_erreur="Error 403 Forbidden",
                        personnes_touchees="inconnu")
    r = extraction.extraire(TEXTE, FauxLLM(faits))
    assert "message_erreur" not in r["details"]  # absent du texte : retiré
    assert "personnes_touchees" not in r["details"]  # inconnu : pas affiché
    assert len(r["resume"]) == 100 and r["resume"].endswith("…")


def test_extraction_cas_reel_du_petit_modele() -> None:
    """Réponse réelle de qwen2.5:0.5b (essai du 10/12/2026) : essais inventés, personnes
    touchées fausses. Les garde-fous la corrigent."""
    texte = ("Outlook keeps asking for my password since this morning, my colleagues have "
             "the same problem")
    faits = FaitsTicket(resume="Outlook keeps asking for my password", appareil="Outlook",
                        depuis="this morning", personnes_touchees="moi",
                        deja_essaye=["I have tried to enter the password",
                                     "I have tried to enter the password again"])
    d = extraction.extraire(texte, FauxLLM(faits))["details"]
    assert d == {"appareil": "Outlook", "depuis": "this morning",
                 "personnes_touchees": "plusieurs"}
    inventes = FaitsTicket(resume="x y z", appareil="Dell XPS 15", depuis="last week")
    assert extraction.extraire(texte, FauxLLM(inventes))["details"] == {
        "personnes_touchees": "plusieurs"}


def test_resume_traduit_ou_interprete_remplace() -> None:
    """Essais réels de qwen2.5:3b : résumé traduit en français, ou contresens."""
    texte = "Outlook keeps asking for my password since this morning"
    r = extraction.extraire(texte, FauxLLM(FaitsTicket(resume="Outlook demande ma passeword")))
    assert r["resume"] == texte and r["source"] == "llm"
    phishing = "I clicked a link in a strange email and typed my password"
    r = extraction.extraire(phishing, FauxLLM(FaitsTicket(resume="password entered incorrectly")))
    assert r["resume"] == phishing
    garde = extraction.extraire(texte, FauxLLM(FaitsTicket(resume="Outlook asks for password")))
    assert garde["resume"] == "Outlook asks for password"  # reformulation proche : gardée


@pytest.mark.parametrize(("texte", "attendu"), [
    ("Nobody can sign in to the portal", "tout_le_monde"),
    ("The whole office has no internet", "tout_le_monde"),
    ("Two coworkers have it too", "plusieurs"),
    ("My VPN drops", None),
])
def test_personnes_par_regles(texte: str, attendu: str | None) -> None:
    assert extraction.personnes_par_regles(texte) == attendu


@pytest.mark.parametrize("erreur", [LLMIndisponible("arrêté"), SortieInvalide("schéma")])
def test_extraction_repli_sur_les_regles(erreur: Exception) -> None:
    r = extraction.extraire(TEXTE, FauxLLM(erreur))
    assert r == {"resume": extraction.resume_par_regles(TEXTE), "details": {},
                 "source": "regles"}
    assert extraction.extraire(TEXTE, None)["source"] == "regles"
    assert extraction.extraire("  ", FauxLLM(erreur))["source"] == "regles"


def test_moteur_avec_extracteur() -> None:
    appels: list[str] = []

    def extracteur(description: str) -> dict[str, Any]:
        appels.append(description)
        return {"resume": "VPN drops", "details": {"appareil": "VPN"}, "source": "llm"}

    moteur = Moteur(Bouchon(), Tickets(None), extracteur)
    conv = Conversation()
    moteur.repondre(conv, "My VPN keeps disconnecting")
    rep = moteur.repondre(conv, action=Action.TECHNICIEN)
    b = rep.brouillon_ticket or {}
    assert (b["resume"], b["details"], b["source_resume"]) == ("VPN drops", {"appareil": "VPN"},
                                                               "llm")
    moteur.repondre(conv, "yes")  # « yes » à la proposition : même description
    assert appels == ["My VPN keeps disconnecting"]  # le LLM n'est appelé qu'une fois
    t = moteur.repondre(conv, action=Action.CONFIRMER).ticket or {}
    assert t["resume"] == "VPN drops" and t["details"] == {"appareil": "VPN"}
    moteur.repondre(conv, "I clicked a phishing link")  # nouvel incident : faits refaits
    assert len(appels) == 2


def test_brouillon_sans_extracteur() -> None:
    moteur = Moteur(Bouchon(), Tickets(None))
    conv = Conversation()
    moteur.repondre(conv, "My VPN keeps disconnecting. It started today.")
    b = moteur.repondre(conv, action=Action.TECHNICIEN).brouillon_ticket or {}
    assert b["resume"] == "My VPN keeps disconnecting." and b["source_resume"] == "regles"


# --- API -----------------------------------------------------------------------------------


@pytest.fixture
def apis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, TestClient]:
    monkeypatch.setattr("support_agent.api.main.get_settings", lambda: Reglages())
    conversations, tickets = Conversations(None), Tickets(tmp_path / "t.jsonl")

    def client(role: str, nom: str) -> TestClient:
        return TestClient(creer_app_test(Bouchon(), conversations, tickets, role=role, nom=nom))

    return {"alice": client("employe", "alice"), "carol": client("employe", "carol"),
            "bob": client("technicien", "bob")}


def _ticket_de(c: TestClient, message: str) -> str:
    cid = c.post("/chat", json={"message": message}).json()["conversation_id"]
    c.post("/chat", json={"conversation_id": cid, "action": "technicien"})
    r = c.post("/tickets", json={"conversation_id": cid})
    assert r.status_code == 201
    return str(r.json()["id"])


def test_api_gestion_par_le_technicien(apis: dict[str, TestClient]) -> None:
    alice, bob = apis["alice"], apis["bob"]
    ident = _ticket_de(alice, "My VPN keeps disconnecting")
    t = bob.patch(f"/tickets/{ident}", json={"assigne": "bob", "statut": "en_cours"}).json()
    assert (t["assigne"], t["statut"]) == ("bob", "en_cours") and t["pris_en_charge_le"]
    assert [e["action"] for e in t["historique"]] == ["creation", "assignation", "statut"]
    assert t["historique"][1]["auteur"] == "bob"
    r = bob.patch(f"/tickets/{ident}", json={"statut": "resolu"})
    assert r.status_code == 409 and "note" in r.json()["detail"]
    assert bob.patch(f"/tickets/{ident}", json={}).status_code == 422  # rien à changer
    t = bob.patch(f"/tickets/{ident}", json={"note": "Router replaced"}).json()
    assert t["note"] == "Router replaced" and t["statut"] == "en_cours"
    bob.patch(f"/tickets/{ident}", json={"statut": "resolu", "note": "Fixed"})
    r = bob.patch(f"/tickets/{ident}", json={"statut": "ouvert"})
    assert r.status_code == 409 and "interdit" in r.json()["detail"]
    assert [x["id"] for x in bob.get("/tickets", params={"assigne": "bob"}).json()] == [ident]
    assert bob.get("/tickets", params={"non_assignes": True}).json() == []
    assert bob.get("/tickets", params={"en_retard": True}).json() == []


def test_api_employe_commente_et_rouvre(apis: dict[str, TestClient]) -> None:
    alice, carol, bob = apis["alice"], apis["carol"], apis["bob"]
    ident = _ticket_de(alice, "My VPN keeps disconnecting")
    r = alice.post(f"/tickets/{ident}/commentaires", json={"texte": "It drops at 10:00"})
    assert r.status_code == 200 and r.json()["historique"][-1]["auteur"] == "alice"
    assert carol.post(f"/tickets/{ident}/commentaires",
                      json={"texte": "hi"}).status_code == 404  # pas son ticket
    assert bob.post(f"/tickets/{ident}/commentaires", json={"texte": "On it"}).status_code == 200
    assert alice.post(f"/tickets/{ident}/rouvrir",
                      json={"raison": "still bad"}).status_code == 409  # pas résolu
    bob.patch(f"/tickets/{ident}", json={"statut": "resolu", "note": "Fixed"})
    assert bob.post(f"/tickets/{ident}/rouvrir",
                    json={"raison": "x" * 5}).status_code == 403  # technicien : PATCH
    assert carol.post(f"/tickets/{ident}/rouvrir", json={"raison": "abc"}).status_code == 404
    r = alice.post(f"/tickets/{ident}/rouvrir", json={"raison": "It drops again"})
    assert r.status_code == 200 and r.json()["statut"] == "ouvert"
    assert [t["id"] for t in alice.get("/mes-tickets").json()] == [ident]
    assert carol.get("/mes-tickets").json() == []
    assert alice.post(f"/tickets/{ident}/commentaires", json={"texte": ""}).status_code == 422
    bob.patch(f"/tickets/{ident}", json={"statut": "ferme", "note": "duplicate"})
    r = alice.post(f"/tickets/{ident}/commentaires", json={"texte": "hello"})
    assert r.status_code == 409


def test_api_export_csv(apis: dict[str, TestClient]) -> None:
    _ticket_de(apis["alice"], "My VPN keeps disconnecting")
    r = apis["bob"].get("/tickets/export.csv")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "tickets.csv" in r.headers["content-disposition"]
    assert "INC-00001" in r.content.decode("utf-8-sig")
    assert apis["alice"].get("/tickets/export.csv").status_code == 403


def test_api_patch_ticket_inconnu(apis: dict[str, TestClient]) -> None:
    r = apis["bob"].patch("/tickets/INC-00404", json={"assigne": "bob"})
    assert r.status_code == 404


def test_api_extracteur_si_ollama_actif(monkeypatch: pytest.MonkeyPatch) -> None:
    from support_agent.api import main

    reglages = Reglages()
    monkeypatch.setattr(main, "get_settings", lambda: reglages)
    svc = main.Services(Bouchon(), Conversations(None), Tickets(None))
    assert svc.extracteur is None  # OLLAMA_ACTIVE=false : règles
    reglages.ollama_active = True
    svc = main.Services(Bouchon(), Conversations(None), Tickets(None))
    vus: list[str] = []
    monkeypatch.setattr(main, "ClientOllama", lambda: "client")
    def extraire(d: str, c: Any) -> dict[str, Any]:
        vus.append(f"{d}|{c}")
        return {}

    monkeypatch.setattr(main, "extraire", extraire)
    extracteur = svc.extracteur
    assert extracteur is not None and svc.extracteur is extracteur  # créé une seule fois
    extracteur("VPN")
    assert vus == ["VPN|client"]


# --- client HTTP ------------------------------------------------------------------------------


def test_client_gestion() -> None:
    import httpx

    recus: list[httpx.Request] = []

    def serveur(req: httpx.Request) -> httpx.Response:
        recus.append(req)
        if req.url.path.endswith(".csv"):
            return httpx.Response(200, content=b"id\nINC-1\n")
        return httpx.Response(200, json=[] if req.method == "GET" else {"id": "INC-1"})

    c = ClientAPI("http://api", "j", transport=httpx.MockTransport(serveur))
    assert c.tickets("ouvert", "bob", True, False) == []
    assert recus[-1].url.params == httpx.QueryParams(
        {"limite": "500", "statut": "ouvert", "assigne": "bob", "non_assignes": "true",
         "en_retard": "false"})
    c.tickets(en_retard=True)
    assert recus[-1].url.params["en_retard"] == "true"
    assert c.mes_tickets() == []
    assert c.maj_ticket("INC-1", "resolu", "done", "bob") == {"id": "INC-1"}
    assert json.loads(recus[-1].content) == {"note": "done", "statut": "resolu",
                                             "assigne": "bob"}
    c.maj_ticket("INC-1", note="n")
    assert json.loads(recus[-1].content) == {"note": "n"}
    c.commenter("INC-1", "hello")
    assert recus[-1].url.path == "/tickets/INC-1/commentaires"
    c.rouvrir("INC-1", "again")
    assert json.loads(recus[-1].content) == {"raison": "again"}
    assert c.export_csv() == b"id\nINC-1\n"


# --- composants -----------------------------------------------------------------------------


def test_composants() -> None:
    faits = ui.details_ticket({"appareil": "laptop", "personnes_touchees": "plusieurs",
                               "deja_essaye": ["restart <b>"]})
    assert "laptop" in faits and "Several colleagues" in faits and "&lt;b&gt;" in faits
    assert ui.details_ticket({}) == ""
    journal = ui.historique([
        {"date": "2026-12-07T10:00:00+00:00", "auteur": "alice", "action": "creation",
         "vers": "ouvert"},
        {"date": "2026-12-07T11:00:00+00:00", "auteur": "bob", "action": "statut",
         "de": "ouvert", "vers": "en_cours", "texte": "On it"},
        {"date": "2026-12-07T12:00:00+00:00", "auteur": "bob", "action": "assignation",
         "vers": ""},
    ])
    assert journal.index("nobody") < journal.index("Open → In progress")  # récent en haut
    assert "On it" in journal and "No history" in ui.historique([])
    brouillon = ui.brouillon_ticket({"resume": "VPN drops", "source_resume": "llm",
                                     "details": {"appareil": "VPN"}, "description": "d"})
    assert "AI-drafted" in brouillon and "VPN drops" in brouillon
    assert "AI-drafted" not in ui.brouillon_ticket({"resume": "x", "description": "d"})
    t = {"id": "INC-1", "statut": "ouvert", "en_retard": True, "resume": "VPN drops",
         "assigne": "", "echeance": "2026-12-07T14:00:00+00:00", "historique": []}
    page = ui.suivi_ticket(t)
    assert "Overdue" in page and "Not assigned yet" in page and "2026-12-07 14:00" in page


# --- pages de l'interface ----------------------------------------------------------------------

FILE = [
    {"id": "INC-00002", "statut": "ouvert", "priorite": "high", "critique": True,
     "cree_le": "2026-12-07T10:00:00+00:00", "echeance": "2026-12-07T14:00:00+00:00",
     "en_retard": True, "assigne": "", "resume": "Phishing link", "description": "phishing",
     "groupe": "Security team", "historique": [], "auteur": "alice"},
    {"id": "INC-00001", "statut": "en_cours", "priorite": "medium", "critique": False,
     "cree_le": "2026-12-07T09:00:00+00:00", "echeance": "2026-12-08T09:00:00+00:00",
     "en_retard": False, "assigne": "testeur", "resume": "VPN drops", "description": "vpn",
     "groupe": "Network", "historique": [], "auteur": "carol"},
]


@pytest.fixture
def file_api(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    appels: list[tuple[Any, ...]] = []

    def tickets(self: ClientAPI, **kw: Any) -> list[dict[str, Any]]:
        appels.append(("tickets", kw))
        return [dict(t) for t in FILE]

    def maj(self: ClientAPI, ident: str, statut: str | None = None, note: str = "",
            assigne: str | None = None) -> dict[str, Any]:
        appels.append(("maj", ident, statut, note, assigne))
        if statut == "ferme":
            raise ErreurAPI("Erreur 409 : interdit")
        return {}

    monkeypatch.setattr(ClientAPI, "tickets", tickets)
    monkeypatch.setattr(ClientAPI, "maj_ticket", maj)
    def commenter(self: ClientAPI, i: str, texte: str) -> dict[str, Any]:
        appels.append(("commenter", i, texte))
        return {}

    monkeypatch.setattr(ClientAPI, "commenter", commenter)
    monkeypatch.setattr(ClientAPI, "export_csv", lambda self: b"id\n")
    return appels


def test_page_file_des_tickets(file_api: list[tuple[Any, ...]]) -> None:
    at = ouvrir_app(page="tickets").run()
    page = html_de(at)
    assert "Ticket queue" in page and "INC-00002" in page and "Overdue" in page
    assert file_api[0] == ("tickets", {"statut": None})
    at.text_input(key="recherche-file").set_value("vpn").run()
    assert "INC-00002" not in html_de(at).split("sa-table")[1]  # recherche locale
    at.text_input(key="recherche-file").set_value("").run()
    at.selectbox(key="ticket-choisi").set_value("INC-00002").run()
    assert '<div class="sa-ticket-id">INC-00002</div>' in html_de(at)
    at.button(key="assigner-moi").click().run()
    assert ("maj", "INC-00002", None, "", "testeur") in file_api
    at.selectbox(key="ticket-choisi").set_value("INC-00002").run()
    assert at.selectbox(key="nouveau-statut").options == ["In progress", "Resolved", "Closed"]
    # dans un formulaire, les valeurs partent avec le bouton : même exécution
    at.selectbox(key="nouveau-statut").select_index(1)  # Resolved
    at.button(key="FormSubmitter:statut-INC-00002-Update").click().run()
    assert "A note is required" in at.error[0].value  # refus avant l'API
    at.selectbox(key="nouveau-statut").select_index(2)  # Closed
    at.text_area(key="note-statut").set_value("dup")
    at.button(key="FormSubmitter:statut-INC-00002-Update").click().run()
    assert ("maj", "INC-00002", "ferme", "dup", None) in file_api
    assert "interdit" in at.error[0].value  # refus de l'API affiché
    at.text_area(key="texte-commentaire").set_value("Calling you now")
    at.button(key="FormSubmitter:commentaire-INC-00002-Send").click().run()
    assert ("commenter", "INC-00002", "Calling you now") in file_api


def test_page_file_vues_export_et_assigne(file_api: list[tuple[Any, ...]]) -> None:
    at = ouvrir_app(page="tickets").run()
    for vue, attendu in (("mine", {"statut": None, "assigne": "testeur"}),
                         ("unassigned", {"statut": None, "non_assignes": True}),
                         ("overdue", {"statut": None, "en_retard": True})):
        at.button_group(key="vue-file").set_value(vue).run()
        assert file_api[-1] == ("tickets", attendu)
    at.button_group(key="vue-file").set_value("all").run()
    at.button(key="exporter").click().run()
    assert at.get("download_button")
    at.selectbox(key="ticket-choisi").set_value("INC-00001").run()
    at.button(key="desassigner").click().run()  # déjà assigné à moi : remettre dans la file
    assert ("maj", "INC-00001", None, "", "") in file_api


def test_page_file_vide_erreur_et_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ClientAPI, "tickets", lambda self, **kw: [])
    at = ouvrir_app(page="tickets").run()
    assert "No ticket here" in html_de(at)

    def panne(self: ClientAPI, **kw: Any) -> list[dict[str, Any]]:
        raise ErreurAPI("API injoignable")

    monkeypatch.setattr(ClientAPI, "tickets", panne)
    at = ouvrir_app(page="tickets").run()
    assert "API injoignable" in at.error[0].value

    def expire(self: ClientAPI, **kw: Any) -> list[dict[str, Any]]:
        raise ErreurAuthentification("Erreur 401 : session expirée")

    monkeypatch.setattr(ClientAPI, "tickets", expire)
    at = ouvrir_app(page="tickets").run()
    assert "jeton" not in at.session_state  # retour à l'écran de connexion


def test_page_file_ticket_ferme(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ClientAPI, "tickets",
                        lambda self, **kw: [{**FILE[1], "statut": "ferme"}])
    at = ouvrir_app(page="tickets").run()
    at.selectbox(key="ticket-choisi").set_value("INC-00001").run()
    assert "can no longer change" in html_de(at)


def test_page_suivi_mes_tickets_commentaire_et_reouverture(
        monkeypatch: pytest.MonkeyPatch) -> None:
    resolu = {**FILE[1], "statut": "resolu", "auteur": "testeur", "note": "Fixed",
              "categorie": "reseau", "priorite": "medium", "delai": "1 business day"}
    appels: list[tuple[str, ...]] = []
    monkeypatch.setattr(ClientAPI, "mes_tickets", lambda self: [resolu, {**FILE[0],
                                                                        "auteur": "testeur"}])
    monkeypatch.setattr(ClientAPI, "ticket", lambda self, i: resolu)

    def commenter(self: ClientAPI, i: str, texte: str) -> dict[str, Any]:
        appels.append(("commenter", i, texte))
        return {}

    def rouvrir(self: ClientAPI, i: str, raison: str) -> dict[str, Any]:
        appels.append(("rouvrir", i, raison))
        raise ErreurAPI("Erreur 409 : seul un ticket résolu depuis moins de 7 jours")

    monkeypatch.setattr(ClientAPI, "commenter", commenter)
    monkeypatch.setattr(ClientAPI, "rouvrir", rouvrir)
    at = ouvrir_app("employe", page="suivi").run()
    at.button(key="mien-INC-00001").click().run()  # un clic sur « My tickets »
    assert '<div class="sa-ticket-id">INC-00001</div>' in html_de(at)
    at.button(key="envoyer-commentaire-INC-00001").click().run()  # vide : refusé
    assert "write a message" in at.error[0].value
    at.text_area(key="commentaire-INC-00001").set_value("Thanks").run()
    at.button(key="envoyer-commentaire-INC-00001").click().run()
    assert ("commenter", "INC-00001", "Thanks") in appels
    at.text_area(key="rouvrir-INC-00001").set_value("Drops again").run()
    at.button(key="rouvrir-btn-INC-00001").click().run()
    assert ("rouvrir", "INC-00001", "Drops again") in appels
    assert "7 jours" in at.error[0].value


def test_page_suivi_session_expiree_au_commentaire(monkeypatch: pytest.MonkeyPatch) -> None:
    t = {**FILE[1], "auteur": "testeur", "categorie": "reseau", "delai": "1 business day"}
    monkeypatch.setattr(ClientAPI, "mes_tickets", lambda self: [t])
    monkeypatch.setattr(ClientAPI, "ticket", lambda self, i: t)

    def expire(self: ClientAPI, i: str, texte: str) -> dict[str, Any]:
        raise ErreurAuthentification("Erreur 401 : session expirée")

    monkeypatch.setattr(ClientAPI, "commenter", expire)
    at = ouvrir_app("employe", page="suivi").run()
    at.button(key="mien-INC-00001").click().run()
    at.text_area(key="commentaire-INC-00001").set_value("Hi").run()
    at.button(key="envoyer-commentaire-INC-00001").click().run()
    assert "jeton" not in at.session_state


def test_mes_tickets_api_injoignable(monkeypatch: pytest.MonkeyPatch) -> None:
    def panne(self: ClientAPI) -> list[dict[str, Any]]:
        raise ErreurAPI("API injoignable")

    monkeypatch.setattr(ClientAPI, "mes_tickets", panne)
    at = ouvrir_app("employe", page="suivi").run()
    assert not at.error and "Enter a ticket number" in html_de(at)


def test_tuiles_de_gestion_dans_les_statistiques(monkeypatch: pytest.MonkeyPatch) -> None:
    t = _ticket()
    stats = statistiques.calculer([], [t], [])
    monkeypatch.setattr(ClientAPI, "stats", lambda self: stats)
    at = ouvrir_app(page="stats").run()
    page = html_de(at)
    assert "Active tickets" in page and "Overdue" in page and "Time to resolve" in page


def test_page_file_erreurs_d_export_et_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ClientAPI, "tickets", lambda self, **kw: [dict(t) for t in FILE])

    def panne(self: ClientAPI) -> bytes:
        raise ErreurAPI("Erreur 500 : export impossible")

    monkeypatch.setattr(ClientAPI, "export_csv", panne)
    at = ouvrir_app(page="tickets").run()
    at.button(key="exporter").click().run()
    assert "export impossible" in at.error[0].value

    def expire(self: ClientAPI, *a: Any, **kw: Any) -> Any:
        raise ErreurAuthentification("Erreur 401 : session expirée")

    monkeypatch.setattr(ClientAPI, "export_csv", expire)
    at = ouvrir_app(page="tickets").run()
    at.button(key="exporter").click().run()
    assert "jeton" not in at.session_state
    monkeypatch.setattr(ClientAPI, "maj_ticket", expire)
    at = ouvrir_app(page="tickets").run()
    at.selectbox(key="ticket-choisi").set_value("INC-00002").run()
    at.button(key="assigner-moi").click().run()
    assert "jeton" not in at.session_state  # session expirée pendant une action
