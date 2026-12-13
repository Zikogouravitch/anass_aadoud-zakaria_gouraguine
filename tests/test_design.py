"""Tests de T18 : système de design (tokens, thèmes, composants, navigation, pages).

Critère de fin : toutes les pages suivent le même thème, clair ou sombre, au choix de
l'utilisateur et mémorisé ; captures avant / après dans `docs/design/`.
"""

from __future__ import annotations

import re
import tomllib
from typing import Any

import pytest

from support_agent.assistant_fichier import MAX_OCTETS
from support_agent.config import RACINE
from support_agent.ui import composants as ui
from support_agent.ui import style
from support_agent.ui.client import ClientAPI, ErreurAPI, ErreurAuthentification
from support_agent.ui.fichier import PAR_PAGE, filtrer
from tests.conftest import html_de, ouvrir_app, pages_visibles

# --- couleurs ----------------------------------------------------------------------------


def luminance(couleur: str) -> float:
    """Luminance relative WCAG 2.x d'une couleur #rrggbb."""
    def canal(c: int) -> float:
        v = c / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(couleur[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * canal(r) + 0.7152 * canal(g) + 0.0722 * canal(b)


def contraste(a: str, b: str) -> float:
    clair, sombre = sorted((luminance(a), luminance(b)), reverse=True)
    return (clair + 0.05) / (sombre + 0.05)


def test_formule_de_contraste() -> None:
    assert contraste("#000000", "#ffffff") == pytest.approx(21)
    assert contraste("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_contrastes_wcag(theme: style.Theme) -> None:
    t = style.TOKENS[theme]
    for fond in ("bg", "surface", "surface-2", "sidebar"):
        assert contraste(t["text"], t[fond]) >= 7, fond  # texte courant : AAA
        assert contraste(t["text-2"], t[fond]) >= 4.5, fond  # texte secondaire : AA
        assert contraste(t["text-3"], t[fond]) >= 3.5, fond  # légendes
    assert contraste("#ffffff", t["accent"]) >= 4.5  # texte blanc des boutons principaux
    assert contraste(t["accent-text"], t["surface"]) >= 4.5  # liens, navigation active
    assert contraste(t["accent-text"], t["accent-soft"]) >= 4.5  # badges bleus
    for ton in ("success", "warning", "danger"):
        assert contraste(t[ton], t[f"{ton}-soft"]) >= 4.5, ton  # badges de statut lisibles
    assert contraste(t["user-text"], t["user-bubble"]) >= 4.5  # bulle de l'employé
    assert contraste(t["chart"], t["surface"]) >= 3  # barres des graphiques


def test_memes_tokens_dans_les_deux_themes() -> None:
    assert style.TOKENS["light"].keys() == style.TOKENS["dark"].keys()
    for theme in ("light", "dark"):
        assert style.TOKENS[theme]["bg"] != style.TOKENS[theme]["surface"]  # cartes visibles


def test_css_central_sans_couleurs_en_dur() -> None:
    """Le CSS n'utilise que les variables du thème (sauf blanc sur accent et dégradés de marque)."""
    variables = set(re.findall(r"var\(--sa-([a-z0-9-]+)\)", style.CSS))
    assert variables <= set(style.TOKENS["light"]) | {"font", "mono"}
    hors_marque = re.sub(r"(linear|radial)-gradient\([^;]*\)", "", style.CSS)
    hors_marque = re.sub(r"\.sa-login-panel[^{]*\{[^}]*\}", "", hors_marque)
    couleurs = set(re.findall(r"#[0-9a-fA-F]{6}\b", hors_marque))
    assert couleurs <= {"#ffffff", "#000"}, couleurs
    assert style.variables("dark").startswith(":root{--sa-bg:#0c0e13;")
    assert "color-scheme:dark" in style.variables("dark")


@pytest.mark.parametrize("selecteur", [
    '[data-testid="stSelectbox"] [role="group"]',         # champ des listes déroulantes
    '[data-testid="stSelectboxVirtualDropdown"]',         # menu ouvert
    'button[data-variant="segmented_control"]',           # « View » de la file des tickets
    '[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"])',  # st.info
])
def test_widgets_natifs_suivent_le_theme(selecteur: str) -> None:
    """Widgets dont Streamlit garde le fond clair (config.toml) : sans ces règles, ils restaient
    blancs en mode sombre, avec un texte clair illisible (constaté sur la 1.1.0)."""
    regle = re.search(re.escape(selecteur) + r"\s*\{([^}]*)\}", style.CSS)
    assert regle is not None, selecteur
    assert "background: var(--sa-" in regle.group(1)


def test_tableau_identifiants_sur_une_ligne() -> None:
    """« INC-00001 » ne se coupe pas ; le résumé garde une largeur lisible (le tableau défile)."""
    assert ".sa-table td.id" in style.CSS
    assert re.search(r"\.sa-table td\.resume \{ min-width: \d+px; \}", style.CSS)


# --- thème : bouton, cookie, déconnexion ---------------------------------------------------


def test_basculer_le_theme_et_le_memoriser() -> None:
    at = ouvrir_app("employe").run()
    assert at.session_state["theme"] == "light"  # sans cookie : clair
    assert "--sa-bg:#f5f6f8" in html_de(at)
    at.button(key="theme-bouton").click().run()
    assert at.session_state["theme"] == "dark"
    page = html_de(at)
    assert "--sa-bg:#0c0e13" in page  # changement immédiat
    assert "document.cookie='sa_theme=dark; path=/; max-age=31536000" in page  # mémorisé
    assert at.button(key="theme-bouton").label == "Light mode"
    at.run()
    assert "document.cookie" not in html_de(at)  # écrit une seule fois
    at.button(key="deconnexion").click().run()
    assert at.session_state["theme"] == "dark"  # le thème survit à la déconnexion
    assert "--sa-bg:#0c0e13" in html_de(at) and not pages_visibles(at)
    at.button(key="theme-connexion").click().run()  # bouton de l'écran de connexion
    assert at.session_state["theme"] == "light"


def test_theme_relu_dans_le_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    class Contexte:
        cookies = {"sa_theme": "dark"}

    class Etat(dict[str, Any]):
        __getattr__ = dict.__getitem__
        __setattr__ = dict.__setitem__

    monkeypatch.setattr(style.st, "context", Contexte())
    monkeypatch.setattr(style.st, "session_state", Etat())
    assert style.theme_courant() == "dark"
    monkeypatch.setattr(style.st, "session_state", Etat())
    Contexte.cookies = {"sa_theme": "<script>"}  # valeur inattendue : thème clair
    assert style.theme_courant() == "light"


# --- composants : sécurité et mise en forme -----------------------------------------------


def test_aucune_balise_injectee() -> None:
    piege = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    for rendu in (ui.message_utilisateur(piege), ui.message_agent(piege),
                  ui.badge(piege), ui.encadre(piege), ui.utilisateur(piege, False),
                  ui.brouillon_ticket({"description": piege, "groupe": piege, "motif": piege,
                                       "articles_essayes": [piege]}),
                  ui.kpis([{"label": piege, "valeur": piege, "aide": piege}]),
                  ui.tableau([("a", piege)], [{"a": ui.esc(piege)}])):
        assert "<script>" not in rendu and "<img" not in rendu
    assert ui.ic('x"><script>') == '<span class="sa-ic" aria-hidden="true">xscript</span>'


def test_liens_cliquables_sans_injection() -> None:
    rendu = ui.lier(ui.esc("open https://www.bing.com. Then <b>x</b>"))
    assert '<a href="https://www.bing.com" target="_blank" rel="noopener noreferrer">' in rendu
    assert "&lt;b&gt;" in rendu  # le reste reste échappé
    assert "href=\"javascript" not in ui.lier(ui.esc("javascript:alert(1)"))


def test_message_agent_carte_solution() -> None:
    texte = ("Let's try this (KB-NET-01, VPN disconnects):\n1. Restart the router\n"
             "2. Reconnect\n(A technician is needed if: the whole office is down)\n\n"
             "Did this solve your problem?")
    rendu = ui.message_agent(texte, {"id": "KB-NET-01", "titre": "VPN disconnects"})
    assert "<p>Let&#x27;s try this:</p>" in rendu  # l'intro perd la référence, gardée en tête
    assert '<span class="sa-kb">KB-NET-01</span>' in rendu
    assert rendu.count("<li>") == 2 and "the whole office is down" in rendu
    assert rendu.index("sa-solution") < rendu.index("Did this solve your problem?")
    # sans article fourni : titre et référence lus dans le texte
    assert '<span class="sa-sol-title">VPN disconnects</span>' in ui.message_agent(texte)
    seule = ui.message_agent("Please call us.\n(A technician is needed if: smoke)")
    assert "sa-solution" not in seule and "A technician is needed if: smoke" in seule


def test_meta_prediction_et_badges() -> None:
    assert ui.meta_prediction(None) == ""
    meta = ui.meta_prediction({"categorie": "securite", "confiance": 1.7, "priorite": "high",
                               "critique": True}, tentative=2)
    assert "Security" in meta and "100%" in meta and "Critical" in meta and "Attempt 2" in meta
    assert 'class="sa-badge danger"><span class="sa-dot"></span>High' in meta
    assert ui.badge_priorite("bizarre") == '<span class="sa-badge neutral"><span class="sa-dot">' \
        "</span>bizarre</span>"
    assert ui.badge("x", "inconnu").startswith('<span class="sa-badge neutral">')
    assert ui.nom_categorie(None) == "—" and ui.nom_categorie("compte_acces") == "Accounts & access"
    assert ui.utilisateur("jean.martin", True).count("JM") == 1


@pytest.mark.parametrize("statut, fait, courant", [("ouvert", 0, 1), ("en_cours", 1, 1),
                                                   ("resolu", 2, 1), ("ferme", 4, 0)])
def test_chronologie(statut: str, fait: int, courant: int) -> None:
    rendu = ui.chronologie(statut)
    assert rendu.count("sa-tl-step done") == fait and rendu.count("sa-tl-step current") == courant


def test_ticket_sans_note_ni_article() -> None:
    t = {"id": "INC-1", "statut": "resolu", "critique": False, "priorite": "low",
         "groupe": "Billing", "delai": "2 days", "description": "x", "categorie": "facturation",
         "motif": None, "articles_essayes": [], "cree_le": None, "maj_le": None, "note": ""}
    rendu = ui.suivi_ticket(t)
    assert "Technician note" not in rendu and '<span class="sa-muted">None</span>' in rendu
    assert "Critical incident" not in rendu and "Created —" in rendu


# --- page fichier : filtres et pagination ---------------------------------------------------

LIGNES = [{"ligne": i, "text": f"message {i} vpn" if i % 2 else f"message {i} printer",
           "article": "KB-NET-01", "groupe": "Network", "categorie": "reseau" if i % 2 else
           "materiel", "priorite": "high" if i < 3 else "low", "critique": i == 0,
           "technicien_requis": False, "delai": "4 hours"} for i in range(60)]


def test_filtrer() -> None:
    assert len(filtrer(LIGNES)) == 60
    assert [x["ligne"] for x in filtrer(LIGNES, critiques_seuls=True)] == [0]
    assert len(filtrer(LIGNES, "VPN")) == 30  # recherche sans tenir compte de la casse
    assert len(filtrer(LIGNES, "printer hardware")) == 30  # plusieurs mots, catégorie en clair
    assert len(filtrer(LIGNES, priorites=["high"])) == 3
    assert len(filtrer(LIGNES, categories=["materiel"], priorites=["high"])) == 2
    assert filtrer(LIGNES, "introuvable") == []


def test_page_fichier_filtres_et_pagination(monkeypatch: pytest.MonkeyPatch) -> None:
    import streamlit as st

    resume = {"lignes": 60, "critiques": 1, "technicien_requis": 0, "indetermines": 0,
              "hors_sujet": 0, "par_categorie": {"reseau": 30, "materiel": 30},
              "par_priorite": {"high": 3, "medium": 0, "low": 57}}

    class Fichier:
        name = "lot.csv"

        def getvalue(self) -> bytes:
            return b"text\nx\n"

    monkeypatch.setattr(ClientAPI, "assist_csv", lambda self, c: {"resume": resume,
                                                                  "lignes": LIGNES})
    monkeypatch.setattr(st, "file_uploader", lambda *a, **kw: Fichier())
    at = ouvrir_app(page="fichier").run()
    page = html_de(at)
    assert page.count("<tr") == PAR_PAGE + 1 and "page 1 / 3" in page
    at.button(key="f-suiv").click().run()
    assert "page 2 / 3" in html_de(at) and "Showing 26–50 of 60" in html_de(at)
    at.button(key="f-prec").click().run()
    assert "page 1 / 3" in html_de(at)
    at.text_input(key="f-recherche").set_value("zzz").run()
    assert "No ticket matches these filters" in html_de(at) and "of 0 ticket" in html_de(at)
    at.text_input(key="f-recherche").set_value("").run()
    at.toggle(key="f-critiques").set_value(True).run()
    assert html_de(at).count("<tr") == 2  # en-tête + le seul critique


# --- pages : erreurs et cas limites ------------------------------------------------------


def test_avis_avec_session_expiree(monkeypatch: pytest.MonkeyPatch) -> None:
    fin: dict[str, Any] = {"conversation_id": "c9", "etat": "resolue", "message": "Great.",
                           "prediction": None, "tentative": 0, "actions": [],
                           "brouillon_ticket": None}

    def expire(self: ClientAPI, *a: Any, **kw: Any) -> dict[str, Any]:
        raise ErreurAuthentification("Erreur 401 : session expirée : reconnectez-vous")

    monkeypatch.setattr(ClientAPI, "chat", lambda self, *a, **kw: fin)
    monkeypatch.setattr(ClientAPI, "feedback", expire)
    at = ouvrir_app("employe").run()
    at.chat_input[0].set_value("VPN").run()
    at.button(key="avis-oui-c9").click().run()
    assert not pages_visibles(at) and "expirée" in at.error[0].value


def test_suivi_avec_session_expiree(monkeypatch: pytest.MonkeyPatch) -> None:
    def expire(self: ClientAPI, ident: str) -> dict[str, Any]:
        raise ErreurAuthentification("Erreur 401 : session expirée : reconnectez-vous")

    monkeypatch.setattr(ClientAPI, "ticket", expire)
    at = ouvrir_app("employe", page="suivi").run()
    at.text_input(key="numero_ticket").set_value("INC-00001")
    at.button(key="FormSubmitter:suivi-Track").click().run()
    assert not pages_visibles(at) and "expirée" in at.error[0].value


def test_connexion_api_injoignable(monkeypatch: pytest.MonkeyPatch) -> None:
    from streamlit.testing.v1 import AppTest

    from tests.test_ui import APP

    def panne(self: ClientAPI, nom: str, mdp: str) -> dict[str, Any]:
        raise ErreurAPI("API injoignable (http://x)")

    monkeypatch.setattr(ClientAPI, "login", panne)
    at = AppTest.from_file(APP, default_timeout=30).run()
    at.text_input(key="nom_connexion").set_value("alice")
    at.text_input(key="mdp_connexion").set_value("x")
    at.button(key="FormSubmitter:connexion-Sign in").click().run()
    assert "injoignable" in at.error[0].value


# --- livraison ----------------------------------------------------------------------------


def test_reglages_streamlit_et_docker() -> None:
    reglages = tomllib.loads((RACINE / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    assert reglages["client"]["toolbarMode"] == "minimal"  # pas de « Deploy »
    assert reglages["theme"]["base"] == "light"  # le sombre est géré par l'application
    assert reglages["theme"]["primaryColor"] == style.TOKENS["light"]["accent"]
    assert reglages["theme"]["backgroundColor"] == style.TOKENS["light"]["bg"]
    # même limite que l'API (assistant_fichier.MAX_OCTETS) : l'écran n'annonce plus « 200MB »
    assert reglages["server"]["maxUploadSize"] * 1024 * 1024 == MAX_OCTETS
    assert "COPY .streamlit ./.streamlit" in (RACINE / "Dockerfile").read_text(encoding="utf-8")
    assert ".streamlit" not in (RACINE / ".dockerignore").read_text(encoding="utf-8").split()
