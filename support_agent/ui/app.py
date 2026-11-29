"""Interface de l'agent (onglets Chat, Track a ticket, A file of tickets, Statistics).

    streamlit run support_agent/ui/app.py     # l'API doit tourner (API_URL dans .env)

Connexion obligatoire (T15). L'employé voit Chat et Track a ticket ; le technicien voit
aussi A file of tickets et Statistics. Le jeton est gardé dans la session du navigateur.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from support_agent.ui.client import ClientAPI, ErreurAPI, ErreurAuthentification
from support_agent.ui.fichier import onglet_fichier
from support_agent.ui.statistiques import onglet_statistiques

LIBELLES = {
    "resolu": "✅ Solved",
    "non_resolu": "❌ Not solved",
    "technicien": "🧑‍🔧 Talk to a technician",
    "confirmer_ticket": "🎫 Create ticket",
    "annuler": "Cancel",
}
COULEURS_PRIORITE = {"high": "red", "medium": "orange", "low": "green"}
STATUTS = {"ouvert": "🟡 Open", "en_cours": "🔵 In progress", "resolu": "🟢 Resolved",
           "ferme": "⚪ Closed"}


def client() -> ClientAPI:
    """Client de CETTE session, avec son jeton (jamais partagé entre utilisateurs)."""
    return ClientAPI(jeton=st.session_state.get("jeton"))


def deconnecter(message: str | None = None) -> None:
    """Oublie le jeton et toute la session : retour à l'écran de connexion."""
    for cle in list(st.session_state.keys()):
        del st.session_state[cle]
    if message:
        st.session_state.message_connexion = message


def connecter(nom: str, mot_de_passe: str) -> None:
    try:
        r = ClientAPI().login(nom.strip(), mot_de_passe)
    except ErreurAPI as e:
        st.session_state.message_connexion = str(e)
        return
    st.session_state.update(jeton=r["access_token"], nom=r["nom"], role=r["role"],
                            message_connexion=None)


def ecran_connexion() -> None:
    st.caption("Sign in to continue.")
    with st.form("connexion"):
        nom = st.text_input("Username", key="nom_connexion")
        mot_de_passe = st.text_input("Password", type="password", key="mdp_connexion")
        envoye = st.form_submit_button("Sign in")
    if envoye:
        connecter(nom, mot_de_passe)
        if st.session_state.get("jeton"):
            st.rerun()
    if st.session_state.get("message_connexion"):
        st.error(st.session_state.message_connexion)


def _etat() -> Any:
    s = st.session_state
    s.setdefault("conversation_id", None)
    s.setdefault("tours", [])  # liste de (role, texte)
    s.setdefault("derniere", None)  # dernière réponse de l'API
    s.setdefault("erreur", None)
    return s


def envoyer(message: str | None = None, action: str | None = None) -> None:
    s = _etat()
    if message:
        s.tours.append(("user", message))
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
    s.tours.append(("assistant", rep["message"]))
    if rep.get("ticket"):
        s.numero_ticket = rep["ticket"]["id"]  # pré-rempli dans l'onglet de suivi


def nouvelle_conversation() -> None:
    s = _etat()
    s.conversation_id, s.tours, s.derniere, s.erreur = None, [], None, None


FINS = {"resolue", "ticket_cree", "fermee"}  # conversation terminée : on demande un avis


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


def zone_avis() -> None:
    s = _etat()
    if s.conversation_id in s.get("avis_donnes", set()):
        st.caption("Thank you for your feedback!")
        return
    st.write("**Was this helpful?**")
    st.text_input("Comment (optional)", key=f"commentaire-{s.conversation_id}",
                  max_chars=1000)
    oui, non = st.columns(2)
    oui.button("👍 Yes", key=f"avis-oui-{s.conversation_id}", on_click=envoyer_avis,
               kwargs={"utile": True})
    non.button("👎 No", key=f"avis-non-{s.conversation_id}", on_click=envoyer_avis,
               kwargs={"utile": False})


def bandeau(rep: dict[str, Any]) -> None:
    p = rep.get("prediction") or {}
    if not p:
        return
    couleur = COULEURS_PRIORITE.get(p.get("priorite", ""), "gray")
    critique = " · :red[**critical**]" if p.get("critique") else ""
    st.caption(f"Category **{p['categorie']}** ({p['confiance']:.0%}) · priority "
               f":{couleur}[{p['priorite']}]{critique}"
               + (f" · attempt {rep['tentative']}" if rep.get("tentative") else ""))


def onglet_chat() -> None:
    s = _etat()
    for role, texte in s.tours:
        with st.chat_message(role):
            st.markdown(texte.replace("\n", "  \n"))
    rep = s.derniere
    if rep:
        bandeau(rep)
        if rep.get("brouillon_ticket"):
            b = rep["brouillon_ticket"]
            with st.expander("Pre-filled ticket (created only if you confirm)", expanded=True):
                st.table({"Field": ["Category", "Team", "Priority", "Response time", "Reason",
                                    "Articles tried", "Description"],
                          "Value": [b["categorie"], b["groupe"], b["priorite"], b["delai"],
                                    b["motif"], ", ".join(b["articles_essayes"]) or "—",
                                    b["description"]]})
        if rep.get("ticket"):
            st.success(f"Ticket **{rep['ticket']['id']}** created · team "
                       f"{rep['ticket']['groupe']} · response within {rep['ticket']['delai']}")
        colonnes = st.columns(max(1, len(rep.get("actions", []))))
        for col, action in zip(colonnes, rep.get("actions", []), strict=False):
            if action in LIBELLES:
                col.button(LIBELLES[action], key=f"{action}-{len(s.tours)}",
                           on_click=envoyer, kwargs={"action": action})
        if rep.get("etat") in FINS:
            zone_avis()
    if s.erreur:
        st.error(s.erreur)
    message = st.chat_input("Describe your IT problem (in English)", max_chars=2000)
    if message and message.strip():  # espaces seuls : ignorés, rien n'est envoyé
        envoyer(message=" ".join(message.split()))
        st.rerun()


def onglet_suivi() -> None:
    _etat()
    with st.form("suivi"):
        ident = st.text_input("Ticket number", placeholder="INC-00001", key="numero_ticket")
        envoye = st.form_submit_button("Track")
    if not (envoye and ident.strip()):
        return
    try:
        t = client().ticket(ident.strip())
    except ErreurAPI as e:
        st.error(str(e))
        return
    st.subheader(f"{t['id']} · {STATUTS.get(t['statut'], t['statut'])}")
    if t["critique"]:
        st.error("Critical incident: handled first.")
    col1, col2, col3 = st.columns(3)
    col1.metric("Priority", t["priorite"])
    col2.metric("Team", t["groupe"])
    col3.metric("Response time", t["delai"])
    st.write(f"**Description** : {t['description']}")
    st.caption(f"Category {t['categorie']} · reason {t['motif']} · articles tried: "
               f"{', '.join(t['articles_essayes']) or '—'} · created {t['cree_le']} · "
               f"updated {t['maj_le']}")
    if t["note"]:
        st.info(f"Technician note: {t['note']}")


def main() -> None:
    st.set_page_config(page_title="IT support agent", page_icon="🛠️")
    st.title("IT support agent")
    if not st.session_state.get("jeton"):
        ecran_connexion()
        return
    technicien = st.session_state.get("role") == "technicien"
    st.sidebar.write(f"Signed in as **{st.session_state.get('nom')}** "
                     f"({'technician' if technicien else 'employee'})")
    st.sidebar.button("Sign out", on_click=deconnecter)
    st.sidebar.button("New conversation", on_click=nouvelle_conversation)
    st.sidebar.caption("Level-1 IT support. Answers come from validated knowledge-base "
                       "articles; critical cases go straight to a technician.")
    noms = ["Chat", "Track a ticket"]
    if technicien:  # le tri d'un fichier et les statistiques sont réservés aux techniciens
        noms += ["A file of tickets", "Statistics"]
    onglets = st.tabs(noms)
    with onglets[0]:
        onglet_chat()
    with onglets[1]:
        onglet_suivi()
    if technicien:
        with onglets[2]:
            onglet_fichier(client())
        with onglets[3]:
            onglet_statistiques(client())


main()
