"""Tests de T23 : documents de kb/, découpage, base vectorielle ChromaDB, contexte, ingestion,
recherche (commande et API) et client Ollama.

ChromaDB tourne en local dans un dossier temporaire, avec le faux encodeur (sac de mots
haché) : mêmes appels que le vrai serveur Docker, sans réseau ni MiniLM. Le serveur ChromaDB,
Ollama et MiniLM réels sont vérifiés par la CI (jobs modele et docker).
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from support_agent import config
from support_agent.config import CATEGORIES, KB
from support_agent.data import Article, DonneesInvalides, charger_base
from support_agent.rag import contexte, decoupage, documents, index, ingestion, llm, recherche
from support_agent.rag.decoupage import Passage
from support_agent.rag.documents import Document, Section
from support_agent.rag.index import IndexIndisponible, IndexVectoriel
from tests.conftest import FauxEncodeur
from tests.conftest import creer_app_test as creer_app

CLIENT = llm.ClientOllama  # la vraie classe (certains tests la remplacent dans llm)

GUIDE = """---
id: GUIDE-TEST
titre: Test guide
categorie: reseau
source: manuel
---
Texte avant le premier titre : ignoré.

## First part

1. Open the VPN client.
2. Connect to the gateway
   and approve the sign-in.

## Second part

A paragraph about Wi-Fi.
"""


def _ecrire(dossier: Path, nom: str, texte: str) -> Path:
    dossier.mkdir(parents=True, exist_ok=True)
    chemin = dossier / nom
    chemin.write_text(texte, encoding="utf-8")
    return chemin


# --- documents ------------------------------------------------------------------------


def test_lire_guide(tmp_path: Path) -> None:
    d = documents.lire_guide(_ecrire(tmp_path, "g.md", GUIDE.replace("\n", "\r\n")))
    assert (d.id, d.titre, d.categorie, d.source, d.origine) == (
        "GUIDE-TEST", "Test guide", "reseau", "manuel", "guide")
    assert [s.titre for s in d.sections] == ["First part", "Second part"]
    assert "ignoré" not in " ".join(s.texte for s in d.sections)
    assert d.sections[0].texte.startswith("1. Open the VPN client.")


@pytest.mark.parametrize(("texte", "message"), [
    ("pas d'en-tête\n## A\nx", "en-tête"),
    ("---\nid GUIDE-X\n---\n## A\nx\n", "ligne d'en-tête"),
    ("---\nid: GUIDE-X\ncategorie: reseau\n---\n## A\nx\n", "champs manquants"),
    ("---\nid: guide-x\ntitre: T\ncategorie: reseau\n---\n## A\nx\n", "identifiant"),
    ("---\nid: GUIDE-X\ntitre: T\ncategorie: cuisine\n---\n## A\nx\n", "catégorie"),
    ("---\nid: GUIDE-X\ntitre: T\ncategorie: reseau\n---\nsans section\n", "aucune section"),
    ("---\nid: GUIDE-X\ntitre: T\ncategorie: reseau\n---\n## Vide\n\n", "aucune section"),
])
def test_guide_invalide(tmp_path: Path, texte: str, message: str) -> None:
    with pytest.raises(DonneesInvalides, match=message):
        documents.lire_guide(_ecrire(tmp_path, "g.md", texte))


def test_article_en_document() -> None:
    a = Article("KB-X-01", "reseau", "Titre", "vpn drops; wifi slow", ("Step one", "Step two"),
                "still broken", "source")
    d = documents.depuis_article(a)
    assert [s.titre for s in d.sections] == ["Symptoms", "Steps", "When to call a technician"]
    assert d.sections[0].texte == "- vpn drops\n- wifi slow"
    assert d.sections[1].texte == "1. Step one\n2. Step two"
    sans = documents.depuis_article(Article("KB-X-02", "reseau", "T", "s", ("e",), " ", ""))
    assert [s.titre for s in sans.sections] == ["Symptoms", "Steps"]


def test_charger_documents(tmp_path: Path) -> None:
    _ecrire(tmp_path, "g.md", GUIDE)
    _ecrire(tmp_path, "README.md", "# Pas un guide")
    articles = charger_base()[:3]
    docs = documents.charger_documents(tmp_path, articles)
    assert [d.id for d in docs] == ["GUIDE-TEST", *[a.id for a in articles]]
    assert documents.charger_documents(tmp_path / "absent", articles)[0].id == articles[0].id
    _ecrire(tmp_path, "h.md", GUIDE)  # même identifiant deux fois
    with pytest.raises(DonneesInvalides, match="double"):
        documents.charger_documents(tmp_path, articles)


def test_guides_du_projet() -> None:
    """kb/ : guides valides, une catégorie IT chacun, toutes les catégories couvertes."""
    docs = documents.charger_documents(KB)
    guides = [d for d in docs if d.origine == "guide"]
    assert len(guides) >= 10
    assert {g.categorie for g in guides} == set(CATEGORIES)
    assert all(len(g.sections) >= 3 and g.source for g in guides)
    assert len(docs) == len(guides) + len(charger_base())


# --- découpage --------------------------------------------------------------------------


def test_blocs() -> None:
    texte = "Intro line\ncontinued\n\n- item one\n  more\n* item two\n3. step\n4) other"
    assert decoupage.blocs(texte) == ["Intro line continued", "- item one more",
                                      "* item two", "3. step", "4) other"]


def test_fenetres_avec_chevauchement() -> None:
    texte = " ".join(f"m{i}" for i in range(100))
    f = decoupage.fenetres(texte, max_mots=40, chevauchement=10)
    assert [len(x.split()) for x in f] == [40, 40, 40]
    assert f[0].split()[-10:] == f[1].split()[:10]  # chevauchement de 10 mots
    assert f[-1].split()[-1] == "m99"  # rien n'est perdu à la fin
    assert decoupage.fenetres("a b c", 40, 10) == ["a b c"]
    for mauvais in (-1, 40):
        with pytest.raises(ValueError):
            decoupage.fenetres(texte, 40, mauvais)


def test_decouper_document() -> None:
    longue = "\n".join(f"{i}. " + " ".join(["word"] * 30) for i in range(1, 5))
    doc = Document("GUIDE-X", "Titre", "reseau", "src",
                   (Section("Steps", longue), Section("Other", "short text")), "guide")
    ps = decoupage.decouper(doc, max_mots=70, chevauchement=10)
    assert [p.id for p in ps] == ["GUIDE-X#1", "GUIDE-X#2", "GUIDE-X#3"]
    assert [p.section for p in ps] == ["Steps", "Steps", "Other"]  # jamais deux sections
    assert ps[0].texte.count("\n") == 1 and ps[0].texte.startswith("1. ")  # étapes entières
    assert all(decoupage.mots(p.texte) <= 70 for p in ps)
    assert ps[2].a_encoder == "Titre. Other. short text"
    assert ps[0].metadonnees()["doc_id"] == "GUIDE-X" and ps[0].metadonnees()["rang"] == 1


def test_bloc_trop_long_coupe() -> None:
    doc = Document("GUIDE-X", "T", "reseau", "", (Section("S", " ".join(["w"] * 200)),), "guide")
    ps = decoupage.decouper(doc, max_mots=90, chevauchement=15)
    assert len(ps) == 3 and all(decoupage.mots(p.texte) <= 90 for p in ps)


def test_vraie_base_sous_la_limite_de_minilm() -> None:
    ps = decoupage.decouper_tout(documents.charger_documents(KB))
    assert all(decoupage.mots(p.texte) <= decoupage.MAX_MOTS for p in ps)
    assert len({p.id for p in ps}) == len(ps)


def test_empreinte() -> None:
    doc = Document("GUIDE-X", "T", "reseau", "", (Section("S", "a b c"),), "guide")
    ps = decoupage.decouper(doc)
    autre = decoupage.decouper(Document("GUIDE-X", "T", "reseau", "",
                                        (Section("S", "a b d"),), "guide"))
    assert decoupage.empreinte(ps) == decoupage.empreinte(list(ps))
    assert decoupage.empreinte(ps) != decoupage.empreinte(autre)


# --- base vectorielle ---------------------------------------------------------------------


def _passage(ident: str, texte: str, categorie: str = "reseau") -> Passage:
    doc = ident.split("#")[0]
    return Passage(ident, doc, f"Titre {doc}", "Steps", categorie, "guide", "", 1, texte)


@pytest.fixture
def base(tmp_path: Path, encodeur: FauxEncodeur) -> IndexVectoriel:
    ix = IndexVectoriel.ouvrir(encodeur, url="", dossier=tmp_path / "chroma")
    ix.remplacer([
        _passage("GUIDE-VPN#1", "vpn keeps disconnecting reconnect the vpn client"),
        _passage("GUIDE-VPN#2", "vpn gateway error code write it down"),
        _passage("GUIDE-VPN#3", "vpn approval request in the authenticator app"),
        _passage("GUIDE-WIFI#1", "wifi slow move closer to the access point"),
        _passage("GUIDE-MDP#1", "password expired reset it on the portal", "compte_acces"),
    ])
    return ix


def test_chercher_par_similarite(base: IndexVectoriel) -> None:
    r = base.chercher("my vpn keeps disconnecting", k=2)
    assert r[0].id == "GUIDE-VPN#1" and r[0].doc_id == "GUIDE-VPN"
    assert 0 < r[1].score < r[0].score <= 1
    assert r[0].titre == "Titre GUIDE-VPN" and r[0].origine == "guide"
    seul = base.chercher("vpn password", k=3, categorie="compte_acces")
    assert [t.id for t in seul] == ["GUIDE-MDP#1"]  # filtre par catégorie


def test_remplacer_sans_doublon(base: IndexVectoriel, tmp_path: Path,
                                encodeur: FauxEncodeur) -> None:
    assert len(base) == 5
    bilan = base.remplacer([_passage("GUIDE-VPN#1", "vpn changed text"),
                            _passage("GUIDE-NEW#1", "new guide")])
    assert bilan == {"passages": 2, "ajoutes": 1, "retires": 4}
    assert len(base) == 2
    rouvert = IndexVectoriel.ouvrir(encodeur, url="", dossier=tmp_path / "chroma")
    assert len(rouvert) == 2  # base persistante sur le disque
    with pytest.raises(ValueError, match="double"):
        base.remplacer([_passage("A#1", "x"), _passage("A#1", "y")])


def test_base_vide(tmp_path: Path, encodeur: FauxEncodeur) -> None:
    ix = IndexVectoriel.ouvrir(encodeur, url="", dossier=tmp_path / "vide")
    with pytest.raises(IndexIndisponible, match="ingestion"):
        ix.chercher("vpn")


def test_serveur_injoignable(encodeur: FauxEncodeur) -> None:
    with pytest.raises(IndexIndisponible, match="injoignable"):
        IndexVectoriel.ouvrir(encodeur, url="http://127.0.0.1:9")


def test_sans_chromadb(monkeypatch: pytest.MonkeyPatch, encodeur: FauxEncodeur) -> None:
    """Exécutable Windows : chromadb n'est pas livré, l'erreur l'explique."""
    import builtins

    vrai_import = builtins.__import__

    def sans(nom: str, *args: Any, **kwargs: Any) -> Any:
        if nom.startswith("chromadb"):
            raise ImportError(nom)
        return vrai_import(nom, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", sans)
    with pytest.raises(IndexIndisponible, match="pas installé"):
        index.ouvrir_client(url="")


def test_client_http_selon_l_adresse(monkeypatch: pytest.MonkeyPatch) -> None:
    import chromadb

    vus: list[dict[str, Any]] = []

    def http(**kw: Any) -> str:
        vus.append(kw)
        return "client"

    monkeypatch.setattr(chromadb, "HttpClient", http)
    assert index.ouvrir_client(url="https://chroma.exemple:8443") == "client"
    assert (vus[0]["host"], vus[0]["port"], vus[0]["ssl"]) == ("chroma.exemple", 8443, True)
    monkeypatch.setenv("CHROMA_URL", "http://chroma")  # adresse lue dans les réglages
    index.ouvrir_client()
    assert (vus[1]["host"], vus[1]["port"], vus[1]["ssl"]) == ("chroma", 8000, False)


# --- contexte -----------------------------------------------------------------------------


def test_contexte(base: IndexVectoriel) -> None:
    c = contexte.recuperer(base, "vpn keeps disconnecting gateway error approval", k=3,
                           score_min=0.05, max_par_doc=2)
    assert len(c.passages) == 2 and c.sources == ["GUIDE-VPN"]  # au plus 2 par document
    assert c.ecartes.get("document", 0) >= 1
    assert c.texte().startswith("[GUIDE-VPN] Titre GUIDE-VPN · Steps\n")
    assert not c.vide


def test_contexte_seuil_et_budget(base: IndexVectoriel) -> None:
    vide = contexte.recuperer(base, "completely unrelated banana", score_min=0.5)
    assert vide.vide and vide.texte() == "" and vide.ecartes["score"] >= 1
    court = contexte.recuperer(base, "vpn wifi password", k=4, score_min=0.0, budget_mots=9)
    assert sum(len(p.texte.split()) for p in court.passages) <= 9
    assert court.ecartes["budget"] >= 1


# --- ingestion et commande de recherche ------------------------------------------------------


def test_ingestion(tmp_path: Path, encodeur: FauxEncodeur) -> None:
    kb = tmp_path / "kb"
    _ecrire(kb, "g.md", GUIDE)
    sortie = tmp_path / "models" / "index_kb.json"
    r = ingestion.ingerer(encodeur, url="", dossier=tmp_path / "chroma", kb=kb, sortie=sortie)
    assert r["guides"] == 1 and r["articles"] == len(charger_base())
    assert r["ajoutes"] == r["passages"] and r["retires"] == 0
    resume = json.loads(sortie.read_text(encoding="utf-8"))
    assert "ajoutes" not in resume and resume["empreinte"] == r["empreinte"]
    assert sum(resume["passages_par_categorie"].values()) == resume["passages"]
    # deuxième passage : rien à ajouter, même résumé (DVC voit un fichier identique)
    texte = sortie.read_text(encoding="utf-8")
    r2 = ingestion.ingerer(encodeur, url="", dossier=tmp_path / "chroma", kb=kb, sortie=sortie)
    assert r2["ajoutes"] == 0 and r2["retires"] == 0 and sortie.read_text("utf-8") == texte
    du_guide = len(decoupage.decouper(documents.lire_guide(kb / "g.md")))
    (kb / "g.md").unlink()  # guide retiré : ses passages quittent la base
    r3 = ingestion.ingerer(encodeur, url="", dossier=tmp_path / "chroma", kb=kb, sortie=None)
    assert r3["retires"] == du_guide == 2 and r3["guides"] == 0


def test_ingestion_controle_le_compte(tmp_path: Path, encodeur: FauxEncodeur,
                                      monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(IndexVectoriel, "__len__", lambda self: 0)
    with pytest.raises(RuntimeError, match="attendus"):
        ingestion.ingerer(encodeur, url="", dossier=tmp_path / "c", kb=tmp_path, sortie=None)


def test_commandes(tmp_path: Path, encodeur: FauxEncodeur, monkeypatch: pytest.MonkeyPatch,
                   capsys: pytest.CaptureFixture[str]) -> None:
    for module in (ingestion, recherche):
        monkeypatch.setattr(module, "charger_encodeur", lambda: encodeur)
    monkeypatch.setattr(ingestion, "RESUME", tmp_path / "index_kb.json")
    dossier = str(tmp_path / "chroma")
    ingestion.main(["--dossier", dossier, "--url", ""])
    assert "guides" in capsys.readouterr().out
    assert json.loads((tmp_path / "index_kb.json").read_text("utf-8"))["guides"] >= 10
    recherche.main(["vpn keeps disconnecting", "--dossier", dossier, "--url", "", "-k", "2"])
    lignes = capsys.readouterr().out.strip().splitlines()
    assert len(lignes) == 2 and "VPN" in lignes[0]
    recherche.main(["vpn keeps disconnecting", "--dossier", dossier, "--url", "",
                    "--contexte", "--categorie", "reseau"])
    sortie = capsys.readouterr().out
    assert sortie.startswith("Contexte : ") and "[" in sortie
    texte = recherche.afficher("zzzz qqqq", encodeur, contexte=True, url="",
                               dossier=Path(dossier))
    assert "vide" in texte


# --- API : GET /kb/recherche ----------------------------------------------------------------


def test_api_recherche(base: IndexVectoriel) -> None:
    c = TestClient(creer_app(index=base, role="employe"))
    r = c.get("/kb/recherche", params={"q": "  my vpn   keeps disconnecting ", "k": 2})
    assert r.status_code == 200
    corps = r.json()
    assert [p["id"] for p in corps][:1] == ["GUIDE-VPN#1"] and len(corps) == 2
    assert set(corps[0]) >= {"doc_id", "titre", "section", "texte", "score", "source"}
    filtre = c.get("/kb/recherche", params={"q": "vpn password", "categorie": "compte_acces"})
    assert [p["doc_id"] for p in filtre.json()] == ["GUIDE-MDP"]
    assert c.get("/kb/recherche", params={"q": "vpn", "categorie": "cuisine"}).status_code == 422
    assert c.get("/kb/recherche", params={"q": "v"}).status_code == 422  # 2 caractères au moins
    assert c.get("/kb/recherche", params={"q": "vpn", "k": 11}).status_code == 422


def test_api_recherche_demande_une_connexion(base: IndexVectoriel) -> None:
    from support_agent.api.main import creer_app as vraie_app

    assert TestClient(vraie_app(index=base)).get("/kb/recherche",
                                                 params={"q": "vpn"}).status_code == 401


def test_api_index_absent_puis_present(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                       encodeur: FauxEncodeur, base: IndexVectoriel) -> None:
    from support_agent.api import main

    monkeypatch.setattr(main, "charger_encodeur", lambda: encodeur)
    ouvertures: list[IndexVectoriel | Exception] = [
        IndexIndisponible("serveur ChromaDB injoignable"),
        IndexVectoriel.ouvrir(encodeur, url="", dossier=tmp_path / "vide"),
        base,
    ]

    def ouvrir(_encodeur: Any) -> IndexVectoriel:
        suivant = ouvertures.pop(0)
        if isinstance(suivant, Exception):
            raise suivant
        return suivant

    monkeypatch.setattr(main.IndexVectoriel, "ouvrir", staticmethod(ouvrir))
    c = TestClient(creer_app())
    r = c.get("/kb/recherche", params={"q": "vpn"})
    assert r.status_code == 503 and "injoignable" in r.json()["detail"]
    r = c.get("/kb/recherche", params={"q": "vpn"})  # base vide : commande d'ingestion
    assert r.status_code == 503 and "ingestion" in r.json()["detail"]
    assert c.get("/kb/recherche", params={"q": "vpn"}).status_code == 200  # serveur prêt
    assert c.get("/kb/recherche", params={"q": "wifi"}).status_code == 200  # gardé ouvert


def test_api_base_videe_ensuite(tmp_path: Path, encodeur: FauxEncodeur) -> None:
    ix = IndexVectoriel.ouvrir(encodeur, url="", dossier=tmp_path / "c")
    ix.remplacer([_passage("GUIDE-A#1", "vpn")])
    c = TestClient(creer_app(index=ix))
    ix.remplacer([])
    assert c.get("/kb/recherche", params={"q": "vpn"}).status_code == 503


# --- client Ollama ----------------------------------------------------------------------------


class Reponse(BaseModel):
    categorie: str
    urgent: bool


def _ollama(contenus: list[str], modeles: tuple[str, ...] = ("qwen2.5:3b",),
            erreur: int | None = None) -> tuple[llm.ClientOllama, list[dict[str, Any]]]:
    """Client branché sur un faux serveur Ollama qui rend les `contenus` dans l'ordre."""
    recus: list[dict[str, Any]] = []

    def serveur(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.40.19"})
        if req.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m} for m in modeles]})
        if erreur is not None:
            return httpx.Response(erreur, text="model not found")
        recus.append(json.loads(req.content))
        return httpx.Response(200, json={
            "model": "qwen2.5:3b", "message": {"role": "assistant", "content": contenus.pop(0)},
            "prompt_eval_count": 12, "eval_count": 5, "total_duration": 1_500_000_000})

    client = CLIENT("http://ollama:11434/", "qwen2.5:3b", 5,
                    transport=httpx.MockTransport(serveur))
    return client, recus


def test_generer() -> None:
    client, recus = _ollama(["Hello!"])
    g = client.generer([{"role": "user", "content": "hi"}])
    assert (g.texte, g.jetons_entree, g.jetons_sortie, g.duree_s) == ("Hello!", 12, 5, 1.5)
    assert recus[0]["stream"] is False and "format" not in recus[0]
    assert recus[0]["options"] == {"temperature": 0.0, "seed": llm.GRAINE}  # reproductible
    assert client.url == "http://ollama:11434"


def test_sortie_structuree_validee() -> None:
    client, recus = _ollama(['{"categorie": "reseau", "urgent": false}'])
    r = client.structure([{"role": "user", "content": "classify"}], Reponse)
    assert r == Reponse(categorie="reseau", urgent=False)
    assert recus[0]["format"] == Reponse.model_json_schema()  # schéma JSON imposé


def test_sortie_corrigee_puis_refusee() -> None:
    client, recus = _ollama(['{"categorie": "reseau"}', '{"categorie": "reseau", "urgent": true}'])
    assert client.structure([{"role": "user", "content": "x"}], Reponse).urgent is True
    correction = recus[1]["messages"]
    assert correction[1]["role"] == "assistant" and "urgent" in correction[2]["content"]
    client, _ = _ollama(["pas du json", "toujours pas"])
    with pytest.raises(llm.SortieInvalide, match="Reponse"):
        client.structure([{"role": "user", "content": "x"}], Reponse)


def test_etat_et_disponibilite() -> None:
    client, _ = _ollama([])
    e = client.etat()
    assert e["modele_present"] and e["version"] == "0.40.19"
    assert client.disponible()
    absent, _ = _ollama([], modeles=("llama3.2:latest",))
    assert not absent.disponible()
    nu = llm.ClientOllama("http://x", "llama3.2", 5, transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}]})))
    assert nu.etat()["modele_present"]  # « llama3.2 » = « llama3.2:latest »


def test_ollama_indisponible() -> None:
    def refuse(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)

    client = llm.ClientOllama("http://127.0.0.1:9", "m", 1, transport=httpx.MockTransport(refuse))
    assert not client.disponible()
    with pytest.raises(llm.LLMIndisponible, match="injoignable"):
        client.generer([{"role": "user", "content": "x"}])
    absent, _ = _ollama([], erreur=404)
    with pytest.raises(llm.LLMIndisponible, match="ollama pull qwen2.5:3b"):
        absent.generer([{"role": "user", "content": "x"}])
    panne, _ = _ollama([], erreur=500)
    with pytest.raises(llm.LLMIndisponible, match="500"):
        panne.generer([{"role": "user", "content": "x"}])


def test_verifier() -> None:
    client, _ = _ollama(['{"ok": true, "mot": "pong"}'])
    assert llm.verifier(client)["structure"] == {"ok": True, "mot": "pong"}
    absent, _ = _ollama([], modeles=())
    with pytest.raises(llm.LLMIndisponible, match="absent"):
        llm.verifier(absent)


def _main_avec(monkeypatch: pytest.MonkeyPatch, fabrique: Callable[..., llm.ClientOllama],
               argv: list[str]) -> int:
    monkeypatch.setattr(llm, "ClientOllama", fabrique)
    return llm.main(argv)


def test_commande_llm(monkeypatch: pytest.MonkeyPatch,
                      capsys: pytest.CaptureFixture[str]) -> None:
    client, _ = _ollama(['{"ok": true, "mot": "pong"}', "Bonjour"])
    assert _main_avec(monkeypatch, lambda *a: client, ["--verifier"]) == 0
    assert '"mot": "pong"' in capsys.readouterr().out
    client2, _ = _ollama(["Bonjour"])
    assert _main_avec(monkeypatch, lambda *a: client2, ["Say hi"]) == 0
    sortie = capsys.readouterr()
    assert sortie.out.strip() == "Bonjour" and "jetons" in sortie.err
    absent, _ = _ollama([], modeles=())
    assert _main_avec(monkeypatch, lambda *a: absent, ["--verifier"]) == 1
    assert "ÉCHEC" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        llm.main([])


# --- réglages -------------------------------------------------------------------------------


def test_reglages_t23(monkeypatch: pytest.MonkeyPatch) -> None:
    for nom in ("CHROMA_URL", "OLLAMA_MODELE", "OLLAMA_DELAI"):
        monkeypatch.delenv(nom, raising=False)
    r = config.Settings(_env_file=None)  # type: ignore[call-arg]
    assert (r.chroma_url, r.ollama_modele, r.ollama_delai) == ("", "qwen2.5:3b", 120.0)
    monkeypatch.setenv("CHROMA_URL", "http://chroma:8000/")
    assert config.Settings(_env_file=None).chroma_url == "http://chroma:8000"  # type: ignore[call-arg]
    for variable, valeur in (("CHROMA_URL", "chroma:8000"), ("OLLAMA_DELAI", "0"),
                             ("OLLAMA_MODELE", "")):
        monkeypatch.setenv(variable, valeur)
        with pytest.raises(ValidationError):
            config.Settings(_env_file=None)  # type: ignore[call-arg]
        monkeypatch.delenv(variable)
