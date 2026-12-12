"""Tests de T15 : comptes, jetons JWT, droits par rôle, propriété des données, interface.

Ici l'application est la vraie : aucun utilisateur n'est simulé, il faut se connecter.
"""

from __future__ import annotations

import io
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

from support_agent import comptes as module_comptes
from support_agent import securite
from support_agent.api.main import creer_app
from support_agent.comptes import CompteInvalide, Comptes, Role, hacher, verifier
from support_agent.stockage import Conversations
from support_agent.tickets import Tickets
from support_agent.ui.client import ClientAPI, ErreurAuthentification
from tests.conftest import html_de, pages_visibles
from tests.test_chat import Bouchon
from tests.test_ui import APP

MDP = "un-mot-de-passe-solide"


class Reglages:
    def __init__(self, secret: str = "s" * 40, duree: int = 30) -> None:
        self.jwt_secret = SecretStr(secret)
        self.jwt_duree_minutes, self.seuil_abstention = duree, 0.5
        self.api_url = "http://localhost:8000"
        self.ollama_active = False  # T24 : brouillon sans LLM


@pytest.fixture(autouse=True)
def reglages(monkeypatch: pytest.MonkeyPatch) -> Reglages:
    r = Reglages()
    monkeypatch.setattr("support_agent.securite.get_settings", lambda: r)
    monkeypatch.setattr("support_agent.api.main.get_settings", lambda: r)
    return r


@pytest.fixture
def api(tmp_path: Path) -> TestClient:
    c = Comptes(tmp_path / "comptes.json")
    c.ajouter("alice", Role.EMPLOYE, MDP)
    c.ajouter("bob", Role.EMPLOYE, MDP)
    c.ajouter("tech", Role.TECHNICIEN, MDP)
    return TestClient(creer_app(Bouchon(), Conversations(None), Tickets(None), comptes=c))


def _entetes(api: TestClient, nom: str) -> dict[str, str]:
    r = api.post("/login", json={"nom": nom, "mot_de_passe": MDP})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# --- mots de passe et comptes -----------------------------------------------------------


def test_hachage() -> None:
    e = hacher(MDP)
    assert e.startswith("scrypt$") and MDP not in e
    assert verifier(MDP, e) and not verifier("autre-mot-de-passe", e)
    assert hacher(MDP) != e  # sel aléatoire
    assert not verifier(MDP, "texte$abimé") and not verifier(MDP, "md5$1$1$1$AA==$AA==")


def test_comptes_regles_et_relecture(tmp_path: Path) -> None:
    f = tmp_path / "comptes.json"
    c = Comptes(f)
    assert c.ajouter(" Alice ", "employe", MDP).nom == "alice"
    for nom, role, mdp, motif in [("alice", "employe", MDP, "existe déjà"),
                                  ("a", "employe", MDP, "nom"),
                                  ("bob", "admin", MDP, "rôle inconnu"),
                                  ("bob", "employe", "court", "10 caractères")]:
        with pytest.raises(CompteInvalide, match=motif):
            c.ajouter(nom, role, mdp)
    assert MDP not in f.read_text(encoding="utf-8")  # jamais en clair sur le disque
    relus = Comptes(f)
    assert len(relus) == 1 and relus.authentifier("ALICE", MDP) is not None
    assert relus.authentifier("alice", "mauvais-mot-de-passe") is None
    assert relus.authentifier("inconnu", MDP) is None
    assert relus.supprimer("alice") and not relus.supprimer("alice")
    assert len(Comptes(f)) == 0


def test_ligne_de_commande(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                           capsys: pytest.CaptureFixture[str]) -> None:
    c = Comptes(tmp_path / "comptes.json")
    monkeypatch.setattr("sys.stdin", io.StringIO(MDP + "\n"))
    module_comptes.main(["ajouter", "anass", "--role", "technicien", "--mot-de-passe-stdin"], c)
    module_comptes.main(["lister"], c)
    assert "anass" in capsys.readouterr().out and "technicien" in str(c.lister()[0].role)
    module_comptes.main(["demo"], c)
    sortie = capsys.readouterr().out
    mdp_demo = sortie.split("employe")[-1].split()[0]
    assert c.authentifier("employe", mdp_demo) is not None  # mot de passe affiché une fois
    module_comptes.main(["supprimer", "anass"], c)
    assert "Supprimé" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="Refusé"):
        module_comptes.main(["demo"], c)  # les comptes de démo existent déjà
    reponses = iter([MDP, "different-mdp"])
    monkeypatch.setattr("getpass.getpass", lambda invite: next(reponses))
    with pytest.raises(SystemExit, match="différents"):
        module_comptes.main(["ajouter", "zoe"], c)
    monkeypatch.setattr("getpass.getpass", lambda invite: MDP)
    module_comptes.main(["ajouter", "zoe"], c)
    assert c.authentifier("zoe", MDP) is not None


# --- jetons ---------------------------------------------------------------------------


def test_jeton_aller_retour() -> None:
    jeton, duree = securite.creer_jeton("alice", Role.EMPLOYE)
    assert duree == 30 * 60
    assert securite.lire_jeton(jeton) == securite.Utilisateur("alice", Role.EMPLOYE)


@pytest.mark.parametrize("cas", ["expire", "autre_secret", "alg_none", "sans_role", "texte"])
def test_jetons_refuses(cas: str) -> None:
    maintenant = datetime.now(UTC)
    contenu: dict[str, Any] = {"sub": "alice", "role": "technicien",
                               "exp": maintenant + timedelta(minutes=5)}
    if cas == "expire":
        jeton, _ = securite.creer_jeton("alice", Role.EMPLOYE,
                                        maintenant=maintenant - timedelta(hours=1))
    elif cas == "autre_secret":
        jeton = jwt.encode(contenu, "x" * 40, algorithm="HS256")
    elif cas == "alg_none":  # se faire passer pour technicien sans signature
        jeton = jwt.encode(contenu, None, algorithm="none")  # type: ignore[arg-type]
    elif cas == "sans_role":
        jeton = jwt.encode({"sub": "alice", "exp": contenu["exp"]}, "s" * 40, algorithm="HS256")
    else:
        jeton = "pas-un-jeton"
    with pytest.raises(Exception) as e:
        securite.lire_jeton(jeton)
    assert getattr(e.value, "status_code", None) == 401
    if cas == "expire":
        assert "expirée" in str(getattr(e.value, "detail", ""))


def test_secret(reglages: Reglages) -> None:
    reglages.jwt_secret = SecretStr("")
    assert securite.secret() == securite._SECRET_DE_SESSION  # secret de session, stable
    assert securite.secret() == securite._SECRET_DE_SESSION
    reglages.jwt_secret = SecretStr("court")
    with pytest.raises(RuntimeError, match="trop court"):
        securite.secret()


# --- API : connexion -------------------------------------------------------------------


def test_login(api: TestClient) -> None:
    r = api.post("/login", json={"nom": "Tech", "mot_de_passe": MDP})
    assert r.status_code == 200
    corps = r.json()
    assert corps["role"] == "technicien" and corps["token_type"] == "bearer"
    assert corps["expire_dans"] == 1800 and corps["nom"] == "tech"
    faux = api.post("/login", json={"nom": "tech", "mot_de_passe": "mauvais-mot-de-passe"})
    inconnu = api.post("/login", json={"nom": "personne", "mot_de_passe": MDP})
    assert faux.status_code == inconnu.status_code == 401
    assert faux.json() == inconnu.json()  # même message : on ne révèle pas les comptes
    assert api.post("/login", json={"nom": "tech"}).status_code == 422


# --- API : droits par rôle -----------------------------------------------------------------

ROUTES_TECHNICIEN = [("get", "/tickets", None), ("get", "/stats", None),
                     ("post", "/assist", {"textes": ["VPN down"]}),
                     ("patch", "/tickets/INC-00001", {"statut": "resolu"})]


def test_sans_jeton_401(api: TestClient) -> None:
    for methode, chemin, corps in [("post", "/chat", {"message": "VPN down"}),
                                   ("post", "/predict", {"text": "VPN down"}),
                                   ("get", "/tickets/INC-00001", None), *ROUTES_TECHNICIEN]:
        r = api.request(methode.upper(), chemin, json=corps)
        assert r.status_code == 401, chemin
        assert r.headers["www-authenticate"] == "Bearer"
    assert api.get("/health").status_code == 200  # reste ouverte
    faux = {"Authorization": "Bearer pas-un-jeton"}
    assert api.post("/chat", json={"message": "VPN"}, headers=faux).status_code == 401


def test_employe_403_sur_les_routes_technicien(api: TestClient) -> None:
    e = _entetes(api, "alice")
    for methode, chemin, corps in ROUTES_TECHNICIEN:
        assert api.request(methode.upper(), chemin, json=corps, headers=e).status_code == 403
    t = _entetes(api, "tech")
    assert api.get("/stats", headers=t).status_code == 200
    assert api.get("/tickets", headers=t).status_code == 200


def test_chacun_ses_conversations_et_tickets(api: TestClient) -> None:
    alice, bob, tech = (_entetes(api, n) for n in ("alice", "bob", "tech"))
    r = api.post("/chat", json={"message": "I clicked a phishing link"}, headers=alice).json()
    cid = r["conversation_id"]
    ticket = api.post("/tickets", json={"conversation_id": cid}, headers=alice).json()
    assert ticket["auteur"] == "alice"
    # Bob ne voit ni la conversation ni le ticket d'Alice (404 : rien n'est révélé)
    assert api.post("/chat", json={"conversation_id": cid, "message": "hi"},
                    headers=bob).status_code == 404
    assert api.get(f"/tickets/{ticket['id']}", headers=bob).status_code == 404
    assert api.post("/feedback", json={"conversation_id": cid, "utile": True},
                    headers=bob).status_code == 404
    # Alice les voit ; le technicien aussi
    assert api.get(f"/tickets/{ticket['id']}", headers=alice).status_code == 200
    assert api.get(f"/tickets/{ticket['id']}", headers=tech).status_code == 200
    assert api.post("/feedback", json={"conversation_id": cid, "utile": True},
                    headers=tech).status_code == 201


def test_jeton_expire_refuse(api: TestClient, reglages: Reglages) -> None:
    reglages.jwt_duree_minutes = -1  # jeton déjà expiré à sa création
    e = _entetes(api, "alice")
    r = api.post("/chat", json={"message": "VPN down"}, headers=e)
    assert r.status_code == 401 and "expirée" in r.json()["detail"]


# --- interface -----------------------------------------------------------------------------


def test_ecran_de_connexion(monkeypatch: pytest.MonkeyPatch) -> None:
    def login(self: ClientAPI, nom: str, mot_de_passe: str) -> dict[str, Any]:
        if mot_de_passe != MDP:
            raise ErreurAuthentification("Erreur 401 : nom ou mot de passe incorrect")
        return {"access_token": "j", "nom": nom, "role": "employe"}

    monkeypatch.setattr(ClientAPI, "login", login)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not pages_visibles(at) and at.button(key="FormSubmitter:connexion-Sign in")
    assert "Level-1 IT support" in html_de(at)  # panneau de présentation
    at.text_input(key="nom_connexion").set_value("alice")
    at.text_input(key="mdp_connexion").set_value("faux")
    at.button(key="FormSubmitter:connexion-Sign in").click().run()
    assert "incorrect" in at.error[0].value and not pages_visibles(at)
    at.text_input(key="mdp_connexion").set_value(MDP)
    at.button(key="FormSubmitter:connexion-Sign in").click().run()
    assert pages_visibles(at) == ["Chat", "Track a ticket"]  # employé : 2 pages
    assert "alice" in html_de(at) and "Employee" in html_de(at)
    next(b for b in at.sidebar.button if b.label == "Sign out").click().run()
    assert not pages_visibles(at) and "jeton" not in at.session_state


def test_onglets_du_technicien() -> None:
    from tests.conftest import ouvrir_app, pages_visibles

    at = ouvrir_app("technicien").run()
    assert pages_visibles(at) == ["Chat", "Track a ticket", "Ticket queue", "A file of tickets",
                                  "Statistics"]
    at.button(key="nav-stats").click().run()
    assert at.session_state["page"] == "stats"
    employe = ouvrir_app("employe", page="stats").run()  # page interdite : retour au chat
    assert employe.session_state["page"] == "chat" and "nav-stats" not in [
        b.key for b in employe.sidebar.button]


def test_session_expiree_revient_a_la_connexion(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.conftest import ouvrir_app, pages_visibles

    def expire(self: ClientAPI, *a: Any, **kw: Any) -> dict[str, Any]:
        raise ErreurAuthentification("Erreur 401 : session expirée : reconnectez-vous")

    monkeypatch.setattr(ClientAPI, "chat", expire)
    at = ouvrir_app("employe").run()
    at.chat_input[0].set_value("My VPN drops").run()
    assert not pages_visibles(at) and "expirée" in at.error[0].value


def test_client_envoie_le_jeton_et_signale_le_401() -> None:
    import httpx

    vus: list[httpx.Request] = []

    def gestion(req: httpx.Request) -> httpx.Response:
        vus.append(req)
        if req.url.path == "/login":
            return httpx.Response(200, json={"access_token": "abc", "nom": "a", "role": "x"})
        return httpx.Response(401, json={"detail": "jeton invalide"})

    c = ClientAPI("http://api", jeton="abc", transport=httpx.MockTransport(gestion))
    assert c.login("a", "b")["access_token"] == "abc"
    assert vus[0].headers["Authorization"] == "Bearer abc"
    with pytest.raises(ErreurAuthentification, match="jeton invalide"):
        c.ticket("INC-00001")  # (stats() est remplacé par conftest)
    assert "authorization" not in ClientAPI("http://api")._http.headers


def test_compte_cree_pendant_que_l_api_tourne(tmp_path: Path) -> None:
    """Bug vu dans Docker : l'API ne voyait pas un compte créé ensuite par la commande."""
    f = tmp_path / "comptes.json"
    api_comptes = Comptes(f)  # l'API démarre : aucun compte
    api = TestClient(creer_app(Bouchon(), Conversations(None), Tickets(None),
                               comptes=api_comptes))
    assert api.post("/login", json={"nom": "carla", "mot_de_passe": MDP}).status_code == 401
    Comptes(f).ajouter("carla", Role.EMPLOYE, MDP)  # autre processus (la commande)
    assert api.post("/login", json={"nom": "carla", "mot_de_passe": MDP}).status_code == 200
    Comptes(f).supprimer("carla")  # supprimé ailleurs : refusé aussitôt
    assert api.post("/login", json={"nom": "carla", "mot_de_passe": MDP}).status_code == 401


def test_deux_processus_ne_s_ecrasent_pas(tmp_path: Path) -> None:
    f = tmp_path / "comptes.json"
    a, b = Comptes(f), Comptes(f)
    a.ajouter("alice", Role.EMPLOYE, MDP)
    b.ajouter("bob", Role.TECHNICIEN, MDP)  # b relit avant d'écrire : alice est gardée
    assert [c.nom for c in Comptes(f).lister()] == ["alice", "bob"]
    with pytest.raises(CompteInvalide, match="existe déjà"):
        b.ajouter("alice", Role.EMPLOYE, MDP)
