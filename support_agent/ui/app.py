"""Interface de l'agent : Chat, Track a ticket, A file of tickets, Statistics.

    streamlit run support_agent/ui/app.py     # l'API doit tourner (API_URL dans .env)

Connexion obligatoire (T15). L'employé voit Chat et Track a ticket ; le technicien voit
aussi Ticket queue (T24), A file of tickets et Statistics. Le jeton est gardé dans la
session du navigateur.

Design (T18) : navigation dans la barre latérale, thème clair / sombre (bouton, mémorisé),
styles dans `style.py`, composants HTML dans `composants.py`. Ce fichier ne fait que la
mise en page et les appels à l'API (inchangés).
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from support_agent.ui import composants as ui
from support_agent.ui.client import ClientAPI, ErreurAPI, ErreurAuthentification
from support_agent.ui.fichier import onglet_fichier
from support_agent.ui.file_tickets import onglet_file
from support_agent.ui.statistiques import onglet_statistiques
from support_agent.ui.style import appliquer, basculer_theme, theme_courant

TITRE = "IT support agent"
# page -> (libellé, icône, réservée aux techniciens)
PAGES = {"chat": ("Chat", ":material/forum:", False),
         "suivi": ("Track a ticket", ":material/manage_search:", False),
         "tickets": ("Ticket queue", ":material/inbox:", True),
         "fichier": ("A file of tickets", ":material/table_view:", True),
         "stats": ("Statistics", ":material/monitoring:", True)}
# action -> (libellé, icône, bouton principal ?)
ACTIONS = {
    "resolu": ("Solved", ":material/check_circle:", True),
    "non_resolu": ("Not solved", ":material/cancel:", False),
    "technicien": ("Talk to a technician", ":material/engineering:", False),
    "confirmer_ticket": ("Create ticket", ":material/confirmation_number:", True),
    "annuler": ("Cancel", ":material/close:", False),
}
SUGGESTIONS = ["My VPN keeps disconnecting every 10 minutes",
               "I forgot my password and my account is locked",
               "Outlook crashes when I open an attachment",
               "The printer on my floor shows a paper jam"]
FINS = {"resolue", "ticket_cree", "fermee"}  # conversation terminée : on demande un avis


def client() -> ClientAPI:
    """Client de CETTE session, avec son jeton (jamais partagé entre utilisateurs)."""
    return ClientAPI(jeton=st.session_state.get("jeton"))


# --- session ------------------------------------------------------------------------------

def deconnecter(message: str | None = None) -> None:
    """Oublie le jeton et toute la session (sauf le thème) : retour à la connexion."""
    theme = st.session_state.get("theme")
    for cle in list(st.session_state.keys()):
        del st.session_state[cle]
    if theme:
        st.session_state.theme = theme
    if message:
        st.session_state.message_connexion = message


def connecter(nom: str, mot_de_passe: str) -> None:
    try:
        r = ClientAPI().login(nom.strip(), mot_de_passe)
    except ErreurAPI as e:
        st.session_state.message_connexion = str(e)
        return
    st.session_state.update(jeton=r["access_token"], nom=r["nom"], role=r["role"],
                            message_connexion=None, page="chat")


def aller(page: str) -> None:
    st.session_state.page = page


def _etat() -> Any:
    s = st.session_state
    s.setdefault("conversation_id", None)
    s.setdefault("tours", [])  # liste de (role, texte, article ou None)
    s.setdefault("derniere", None)  # dernière réponse de l'API
    s.setdefault("erreur", None)
    return s


# --- appels à l'API (logique inchangée) ----------------------------------------------------

def envoyer(message: str | None = None, action: str | None = None) -> None:
    s = _etat()
    if message:
        s.tours.append(("user", message, None))
    try:
        rep = client().chat(message, s.conversation_id, action)
    except ErreurAuthentification as e:
        deconnecter(str(e))
        return
    except ErreurAPI as e:
        s.erreur = str(e)
        return
    s.erreur = None
    s.conversation_id = rep["conversation_id"]
    s.derniere = rep
    s.tours.append(("assistant", rep["message"], rep.get("article")))
    if rep.get("ticket"):
        s.numero_ticket = rep["ticket"]["id"]  # pré-rempli dans la page de suivi


def nouvelle_conversation() -> None:
    s = _etat()
    s.conversation_id, s.tours, s.derniere, s.erreur = None, [], None, None


def envoyer_avis(utile: bool) -> None:
    s = _etat()
    commentaire = st.session_state.get(f"commentaire-{s.conversation_id}", "")
    try:
        client().feedback(s.conversation_id, utile, commentaire)
    except ErreurAuthentification as e:
        deconnecter(str(e))
        return
    except ErreurAPI as e:
        s.erreur = str(e)
        return
    s.avis_donnes = {*s.get("avis_donnes", set()), s.conversation_id}
    st.session_state.pop("stats", None)  # les statistiques seront recalculées


def suivre(ident: str) -> None:
    """« Track this ticket » : ouvre la page de suivi avec le ticket déjà chargé."""
    st.session_state.numero_ticket = ident
    st.session_state.suivi_auto = True
    st.session_state.page = "suivi"


# --- écran de connexion -------------------------------------------------------------------

def ecran_connexion() -> None:
    with st.container(key="login"):
        gauche, droite = st.columns([1.15, 1], gap="large")
        gauche.html(ui.panneau_connexion())
        with droite:
            with st.container(key="theme-login", horizontal=True, horizontal_alignment="right"):
                sombre = theme_courant() == "dark"
                st.button("Light mode" if sombre else "Dark mode", on_click=basculer_theme,
                          icon=":material/light_mode:" if sombre else ":material/dark_mode:",
                          type="tertiary", key="theme-connexion")
            with st.container(key="card-login"):
                st.html('<div class="sa-login-title">Welcome back</div>'
                        '<div class="sa-login-sub">Sign in to your support workspace.</div>')
                with st.form("connexion", border=False):
                    nom = st.text_input("Username", key="nom_connexion", autocomplete="username",
                                        placeholder="e.g. j.martin")
                    mot_de_passe = st.text_input("Password", type="password", key="mdp_connexion",
                                                 autocomplete="current-password",
                                                 placeholder="Your password")
                    envoye = st.form_submit_button("Sign in", type="primary", width="stretch",
                                                   icon=":material/login:")
                if envoye:
                    connecter(nom, mot_de_passe)
                    if st.session_state.get("jeton"):
                        st.rerun()
                if st.session_state.get("message_connexion"):
                    st.error(st.session_state.message_connexion, icon=":material/lock:")
                st.html('<div class="sa-login-foot">No account yet? Ask your IT team. Passwords '
                        "are never shown to the assistant.</div>")


# --- barre latérale -------------------------------------------------------------------------

def pages_autorisees(technicien: bool) -> list[str]:
    return [p for p, (_, _, reservee) in PAGES.items() if technicien or not reservee]


def basculer_llm() -> None:
    """Rappel de l'interrupteur : demande à l'API d'activer / désactiver le LLM local."""
    try:
        st.session_state.etat_llm = client().changer_llm(bool(st.session_state.get("llm-actif")))
        st.session_state.pop("erreur_llm", None)
    except ErreurAuthentification as e:
        deconnecter(str(e))
    except ErreurAPI as e:  # Ollama arrêté ou modèle absent : l'interrupteur revient à off
        st.session_state.erreur_llm = str(e)
        st.session_state.pop("etat_llm", None)


def zone_llm() -> None:
    """Technicien : LLM local (Ollama) détecté au démarrage, activable sans redémarrer."""
    if "etat_llm" not in st.session_state:
        try:
            st.session_state.etat_llm = client().etat_llm()
        except ErreurAPI:
            return  # API injoignable : la page affiche déjà l'erreur
    etat = st.session_state.etat_llm
    st.html(ui.nav_label("Assistant"))
    with st.container(key="llm"):
        st.session_state["llm-actif"] = bool(etat["actif"])
        st.toggle(f"Local AI · {etat['modele']}", key="llm-actif", on_change=basculer_llm,
                  help="AI-written steps with sources and structured ticket drafts. "
                       "Off: validated articles and rule-based drafts.")
        if st.session_state.get("erreur_llm"):
            st.html(ui.encadre(str(st.session_state.erreur_llm), "danger", "error"))
            return
        st.html(f'<div class="sa-card-sub">{ui.esc(etat["raison"])}</div>')
        if etat["actif"] and not etat.get("reponses"):
            st.html(ui.encadre("Vector base not available (not built yet, or Windows app "
                               "without ChromaDB): answers use the validated articles, the AI "
                               "writes ticket drafts only.", "info", "info"))


def barre_laterale(technicien: bool, page: str) -> None:
    with st.sidebar:
        st.html(ui.marque())
        st.html(ui.nav_label("Workspace"))
        with st.container(key="nav"):
            for cle in pages_autorisees(technicien):
                libelle, icone, _ = PAGES[cle]
                st.button(libelle, icon=icone, key=f"nav-{cle}", on_click=aller, args=(cle,),
                          type="primary" if cle == page else "secondary", width="stretch")
        if technicien:
            zone_llm()
        st.html(ui.nav_label("Account"))
        with st.container(key="compte"):
            st.html(ui.utilisateur(str(st.session_state.get("nom")), technicien))
            sombre = theme_courant() == "dark"
            st.button("Light mode" if sombre else "Dark mode", on_click=basculer_theme,
                      icon=":material/light_mode:" if sombre else ":material/dark_mode:",
                      key="theme-bouton", width="stretch")
            st.button("Sign out", on_click=deconnecter, icon=":material/logout:",
                      key="deconnexion", width="stretch")


# --- page Chat ----------------------------------------------------------------------------

def zone_avis() -> None:
    s = _etat()
    if s.conversation_id in s.get("avis_donnes", set()):
        st.html(ui.encadre("Thank you for your feedback!", "success", "favorite"))
        return
    with st.container(key="card-avis-chat"):
        st.html(ui.titre_carte("Was this helpful?", "rate_review",
                               "Your answer improves the assistant's statistics."))
        st.text_input("Comment (optional)", key=f"commentaire-{s.conversation_id}",
                      max_chars=1000, placeholder="Tell us what worked or what did not")
        with st.container(horizontal=True):
            st.button("Yes", icon=":material/thumb_up:", key=f"avis-oui-{s.conversation_id}",
                      on_click=envoyer_avis, kwargs={"utile": True})
            st.button("No", icon=":material/thumb_down:", key=f"avis-non-{s.conversation_id}",
                      on_click=envoyer_avis, kwargs={"utile": False})


def fil_de_discussion(s: Any) -> str:
    messages = []
    derniere = len(s.tours) - 1
    for i, (role, texte, article) in enumerate(s.tours):
        if role == "user":
            messages.append(ui.message_utilisateur(texte))
        else:
            meta = ""
            if i == derniere and s.derniere:
                meta = ui.meta_prediction(s.derniere.get("prediction"),
                                          s.derniere.get("tentative") or 0)
                # T25 : sources de la réponse générée, ou pourquoi c'est l'article
                meta += ui.sources_reponse(s.derniere.get("sources") or [],
                                           s.derniere.get("generation") or "")
            messages.append(ui.message_agent(texte, article, meta))
    return ui.fil(messages)


def boutons_actions(rep: dict[str, Any], n: int) -> None:
    actions = [a for a in rep.get("actions", []) if a in ACTIONS]
    if not actions:
        return
    with st.container(key="actions", horizontal=True):
        for action in actions:
            libelle, icone, principal = ACTIONS[action]
            st.button(libelle, icon=icone, key=f"{action}-{n}",
                      type="primary" if principal else "secondary",
                      on_click=envoyer, kwargs={"action": action})


def onglet_chat() -> None:
    s = _etat()
    with st.container(key="page-chat"):
        gauche, droite = st.columns([4, 1.3], vertical_alignment="bottom")
        gauche.html(ui.entete("Chat", "Your AI assistant for level-1 IT support."))
        droite.button("New conversation", on_click=nouvelle_conversation, key="nouvelle",
                      icon=":material/add_comment:", width="stretch",
                      disabled=not s.tours)
        if not s.tours:
            st.html(ui.accueil_chat(str(s.get("nom") or "there")))
            with st.container(key="suggestions"):
                for ligne in (SUGGESTIONS[:2], SUGGESTIONS[2:]):
                    for col, texte in zip(st.columns(2), ligne, strict=True):
                        col.button(texte, key=f"suggestion-{SUGGESTIONS.index(texte)}",
                                   icon=":material/arrow_outward:", on_click=envoyer,
                                   kwargs={"message": texte}, width="stretch")
        else:
            st.html(fil_de_discussion(s))
        rep = s.derniere
        if rep:
            if rep.get("brouillon_ticket"):
                st.html(ui.brouillon_ticket(rep["brouillon_ticket"]))
            if rep.get("ticket"):
                st.html(ui.ticket_cree(rep["ticket"]))
                st.button("Track this ticket", icon=":material/manage_search:", key="suivre",
                          on_click=suivre, args=(rep["ticket"]["id"],))
            boutons_actions(rep, len(s.tours))
            if rep.get("etat") in FINS:
                zone_avis()
        if s.erreur:
            st.error(s.erreur, icon=":material/error:")
    message = st.chat_input("Describe your IT problem (in English)", max_chars=2000)
    if message and message.strip():  # espaces seuls : ignorés, rien n'est envoyé
        envoyer(message=" ".join(message.split()))
        st.rerun()


# --- page Track a ticket ------------------------------------------------------------------

def mes_tickets() -> None:
    """T24 : les tickets de l'utilisateur, un clic pour les suivre."""
    try:
        tickets = client().mes_tickets()
    except ErreurAuthentification as e:
        deconnecter(str(e))
        st.rerun()
    except ErreurAPI:
        return  # liste de confort : la recherche par numéro affichera l'erreur s'il y en a une
    if not tickets:
        return
    with st.container(key="card-mes-tickets"):
        st.html(ui.titre_carte("My tickets", "confirmation_number",
                               "Tickets you created, most urgent first"))
        with st.container(horizontal=True):
            for t in tickets[:12]:
                libelle = f"{t['id']} · {ui.STATUTS.get(t['statut'], (t['statut'],))[0]}"
                st.button(libelle, key=f"mien-{t['id']}", on_click=suivre, args=(t["id"],),
                          icon=":material/alarm:" if t.get("en_retard") else None)


def agir_sur_ticket(action: str, ident: str) -> None:
    """Commentaire ou réouverture depuis la page de suivi (texte lu dans la session)."""
    texte = str(st.session_state.get(f"{action}-{ident}", "")).strip()
    if not texte:
        st.session_state.erreur_suivi = "Please write a message first."
        return
    try:
        if action == "commentaire":
            client().commenter(ident, texte)
        else:
            client().rouvrir(ident, texte)
    except ErreurAuthentification as e:
        deconnecter(str(e))
        return
    except ErreurAPI as e:
        st.session_state.erreur_suivi = str(e)
        return
    st.session_state.erreur_suivi = None
    st.session_state[f"{action}-{ident}"] = ""
    suivre(ident)  # recharge la fiche à jour


def zone_echanges(t: dict[str, Any]) -> None:
    """T24 : commenter, et rouvrir un ticket résolu (l'auteur, 7 jours)."""
    if t["statut"] == "ferme":
        return
    reouvrable = t["statut"] == "resolu" and t.get("auteur") == st.session_state.get("nom")
    colonnes = st.columns(2 if reouvrable else 1, gap="medium")
    with colonnes[0], st.container(key="card-commenter"):
        st.html(ui.titre_carte("Add a comment", "chat", "The technician sees it in the ticket"))
        st.text_area("Comment", key=f"commentaire-{t['id']}", max_chars=1000,
                     label_visibility="collapsed")
        st.button("Send", icon=":material/send:", key=f"envoyer-commentaire-{t['id']}",
                  on_click=agir_sur_ticket, args=("commentaire", t["id"]))
    if reouvrable:
        with colonnes[1], st.container(key="card-rouvrir"):
            st.html(ui.titre_carte("Still not working?", "replay",
                                   "Reopen within 7 days of the resolution"))
            st.text_area("Reason", key=f"rouvrir-{t['id']}", max_chars=1000,
                         label_visibility="collapsed", placeholder="What happens again?")
            st.button("Reopen the ticket", icon=":material/replay:", key=f"rouvrir-btn-{t['id']}",
                      type="primary", on_click=agir_sur_ticket, args=("rouvrir", t["id"]))
    if st.session_state.get("erreur_suivi"):
        st.error(st.session_state.erreur_suivi, icon=":material/error:")


def onglet_suivi() -> None:
    _etat()
    st.html(ui.entete("Track a ticket", "Follow the progress of a ticket with its number."))
    mes_tickets()
    with st.container(key="card-recherche"), st.form("suivi", border=False):
        champ, bouton = st.columns([4, 1], vertical_alignment="bottom")
        ident = champ.text_input("Ticket number", placeholder="INC-00001", key="numero_ticket")
        envoye = bouton.form_submit_button("Track", icon=":material/search:", type="primary",
                                           width="stretch")
    auto = st.session_state.pop("suivi_auto", False)
    if (envoye or auto) and ident.strip():  # T24 : le ticket reste affiché entre deux clics
        st.session_state.ticket_affiche = ident.strip().upper()
    if not ident.strip() or st.session_state.get("ticket_affiche") != ident.strip().upper():
        st.html(ui.vide("confirmation_number", "Enter a ticket number",
                        "You received it when the ticket was created, e.g. INC-00001."))
        return
    try:
        t = client().ticket(ident.strip())
    except ErreurAuthentification as e:
        deconnecter(str(e))
        st.rerun()
    except ErreurAPI as e:
        st.error(str(e), icon=":material/error:")
        return
    st.html(ui.suivi_ticket(t))
    zone_echanges(t)


# --- assemblage ---------------------------------------------------------------------------

def main() -> None:
    st.set_page_config(page_title=TITRE, page_icon=":material/support_agent:", layout="wide",
                       initial_sidebar_state="auto")  # fermée sur téléphone
    appliquer()
    if not st.session_state.get("jeton"):
        ecran_connexion()
        return
    technicien = st.session_state.get("role") == "technicien"
    page = st.session_state.get("page", "chat")
    if page not in pages_autorisees(technicien):  # un employé ne voit pas les pages technicien
        page = st.session_state.page = "chat"
    barre_laterale(technicien, page)
    if page == "chat":
        onglet_chat()
    elif page == "suivi":
        onglet_suivi()
    elif page == "tickets":
        onglet_file(client(), str(st.session_state.get("nom")))
    elif page == "fichier":
        onglet_fichier(client())
    else:
        onglet_statistiques(client())


main()
