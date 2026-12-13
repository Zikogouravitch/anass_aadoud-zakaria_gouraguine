"""Page « Ticket queue » (T24, techniciens) : la file des tickets et leur gestion.

- vue : tous, les miens, non assignés, en retard ; filtre par statut ; recherche ;
- tableau trié comme l'API (critiques, puis priorité, puis plus récents) ;
- un ticket ouvert : fiche complète (historique compris), « Assign to me », changement de
  statut limité aux transitions permises (note obligatoire pour résoudre ou fermer),
  commentaire visible par l'employé ;
- export CSV de tous les tickets.

Les règles sont appliquées par l'API (409 avec la raison) : la page ne fait que proposer
les seuls choix possibles et afficher les refus.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from support_agent.tickets import NOTE_OBLIGATOIRE, TRANSITIONS, Statut
from support_agent.ui import composants as ui
from support_agent.ui.client import ClientAPI, ErreurAPI, ErreurAuthentification

VUES = {"all": "All", "mine": "Mine", "unassigned": "Unassigned", "overdue": "Overdue"}
FILTRES_STATUT = {"": "Any status", **{k: v[0] for k, v in ui.STATUTS.items()}}


def charger(client: ClientAPI, vue: str, statut: str, moi: str) -> list[dict[str, Any]]:
    filtres: dict[str, Any] = {"statut": statut or None}
    if vue == "mine":
        filtres["assigne"] = moi
    elif vue == "unassigned":
        filtres["non_assignes"] = True
    elif vue == "overdue":
        filtres["en_retard"] = True
    return client.tickets(**filtres)


def rechercher(tickets: list[dict[str, Any]], texte: str) -> list[dict[str, Any]]:
    mots = texte.lower().split()
    if not mots:
        return tickets
    return [t for t in tickets
            if all(m in " ".join(str(t.get(c, "")) for c in
                                 ("id", "resume", "description", "auteur", "assigne",
                                  "groupe")).lower() for m in mots)]


def lignes_tableau(tickets: list[dict[str, Any]]) -> list[dict[str, str]]:
    return [{
        "id": f"<b>{ui.esc(t['id'])}</b>",
        "cree": ui.esc(ui._date(t.get("cree_le"))),
        "priorite": ui.badge_priorite(t.get("priorite")),
        "statut": ui.badge_statut(t["statut"]),
        "assigne": ui.esc(t.get("assigne") or "—"),
        "echeance": ui.esc(ui._date(t.get("echeance")))
        + (" " + ui.badge_retard() if t.get("en_retard") else ""),
        "resume": ui.esc(t.get("resume") or t.get("description", "")[:80]),
    } for t in tickets]


def statuts_possibles(statut: str) -> list[str]:
    return sorted((str(s) for s in TRANSITIONS[Statut(statut)]), key=ui.ORDRE_STATUTS.index)


def expirer(e: ErreurAuthentification) -> None:
    """Session expirée : retour à l'écran de connexion, avec le message (comme app.py)."""
    st.session_state.pop("jeton", None)
    st.session_state.message_connexion = str(e)


def _executer(action: Any, *args: Any, **kwargs: Any) -> bool:
    """Appelle l'API ; un refus (409, 422...) est affiché, la session expirée déconnecte."""
    try:
        action(*args, **kwargs)
    except ErreurAuthentification as e:
        expirer(e)
        return False
    except ErreurAPI as e:
        st.session_state.erreur_file = str(e)
        return False
    st.session_state.pop("erreur_file", None)
    st.session_state.pop("file_tickets", None)  # la liste sera relue
    return True


def _bouton(action: Any, *args: Any, **kwargs: Any) -> None:
    """Rappel d'un bouton (Streamlit attend une fonction sans valeur de retour)."""
    _executer(action, *args, **kwargs)


def actions_ticket(client: ClientAPI, t: dict[str, Any], moi: str) -> None:
    statut = t["statut"]
    if statut == "ferme":
        st.html(ui.encadre("Closed: this ticket can no longer change.", "info", "lock"))
        return
    with st.container(horizontal=True):
        if t.get("assigne") != moi:
            st.button("Assign to me", icon=":material/person_add:", key="assigner-moi",
                      type="primary", on_click=_bouton,
                      args=(client.maj_ticket, t["id"]), kwargs={"assigne": moi})
        if t.get("assigne"):
            st.button("Put back in the queue", icon=":material/person_remove:", key="desassigner",
                      on_click=_bouton, args=(client.maj_ticket, t["id"]),
                      kwargs={"assigne": ""})
    gauche, droite = st.columns(2, gap="medium")
    with gauche, st.container(key="card-statut"):
        st.html(ui.titre_carte("Change the status", "swap_horiz",
                               "A note is required to resolve or close"))
        with st.form(f"statut-{t['id']}", border=False):
            possibles = statuts_possibles(statut)
            nouveau = st.selectbox("New status", possibles, key="nouveau-statut",
                                   format_func=lambda s: ui.STATUTS[s][0])
            note = st.text_area("Note", key="note-statut", max_chars=2000,
                                placeholder="What was done, or why the ticket is closed")
            if st.form_submit_button("Update", icon=":material/save:", type="primary"):
                if Statut(nouveau) in NOTE_OBLIGATOIRE and not note.strip():
                    st.session_state.erreur_file = "A note is required for this status."
                else:
                    _executer(client.maj_ticket, t["id"], statut=nouveau, note=note)
                st.rerun()
    with droite, st.container(key="card-commentaire"):
        st.html(ui.titre_carte("Comment", "chat", "Visible to the employee"))
        with st.form(f"commentaire-{t['id']}", border=False, clear_on_submit=True):
            texte = st.text_area("Message", key="texte-commentaire", max_chars=1000)
            if st.form_submit_button("Send", icon=":material/send:") and texte.strip():
                _executer(client.commenter, t["id"], texte)
                st.rerun()


def export(client: ClientAPI) -> None:
    if st.button("Export CSV", icon=":material/download:", key="exporter", width="stretch"):
        try:
            st.session_state.export_csv = client.export_csv()
        except ErreurAuthentification as e:
            expirer(e)
            st.rerun()
        except ErreurAPI as e:
            st.error(str(e), icon=":material/error:")
    if st.session_state.get("export_csv"):
        st.download_button("Download tickets.csv", st.session_state.export_csv,
                           file_name="tickets.csv", mime="text/csv", key="telecharger",
                           icon=":material/file_download:", width="stretch")


def onglet_file(client: ClientAPI, moi: str) -> None:
    gauche, droite = st.columns([4, 1.3], vertical_alignment="bottom")
    gauche.html(ui.entete("Ticket queue", "Pick a ticket, update it and keep the employee "
                          "informed."))
    with droite:
        export(client)
    with st.container(key="card-filtres", horizontal=True):
        vue = st.segmented_control("View", list(VUES), format_func=lambda v: VUES[v],
                                   key="vue-file", default="all") or "all"
        statut = st.selectbox("Status", list(FILTRES_STATUT),
                              format_func=lambda s: FILTRES_STATUT[s], key="statut-file") or ""
        texte = st.text_input("Search", key="recherche-file", placeholder="ID, words, name...")
    cle = (vue, statut)
    if st.session_state.get("file_cle") != cle:
        st.session_state.pop("file_tickets", None)
    if "file_tickets" not in st.session_state:
        try:
            st.session_state.file_tickets = charger(client, vue, statut, moi)
        except ErreurAuthentification as e:
            expirer(e)
            st.rerun()
        except ErreurAPI as e:
            st.error(str(e), icon=":material/error:")
            return
        st.session_state.file_cle = cle
    tickets = rechercher(st.session_state.file_tickets, texte)
    st.html(ui.kpis([
        {"label": "Shown", "valeur": len(tickets), "icone": "confirmation_number"},
        {"label": "Overdue", "valeur": sum(bool(t.get("en_retard")) for t in tickets),
         "icone": "alarm", "ton": "danger"},
        {"label": "Unassigned", "valeur": sum(not t.get("assigne") for t in tickets
                                               if t["statut"] in {"ouvert", "en_cours"}),
         "icone": "person_off", "ton": "warning"},
        {"label": "Mine", "valeur": sum(t.get("assigne") == moi for t in tickets),
         "icone": "person", "ton": "success"},
    ]))
    if not tickets:
        st.html(ui.vide("inbox", "No ticket here", "Change the view or the filters."))
        return
    st.html(ui.tableau([("id", "Ticket"), ("cree", "Created"), ("priorite", "Priority"),
                        ("statut", "Status"), ("assigne", "Assigned to"),
                        ("echeance", "Due by"), ("resume", "Summary")],
                       lignes_tableau(tickets), [bool(t.get("critique")) for t in tickets]))
    ids = [t["id"] for t in tickets]
    choisi = st.selectbox("Open a ticket", ids, key="ticket-choisi", index=None,
                          placeholder="Choose a ticket to manage it")
    if st.session_state.get("erreur_file"):
        st.error(st.session_state.erreur_file, icon=":material/block:")
    if choisi:
        t = next(x for x in tickets if x["id"] == choisi)
        st.html(ui.suivi_ticket(t))
        actions_ticket(client, t, moi)
