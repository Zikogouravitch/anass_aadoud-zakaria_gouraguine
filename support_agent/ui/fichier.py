"""Page « A file of tickets » : un CSV de tickets classé et trié, cas critiques en tête.

Présentation (T18) : indicateurs, deux graphiques (par catégorie, par priorité), puis un
tableau avec recherche, filtres (priorité, catégorie, critiques seuls), badges, pagination et
export (fichier complet ou vue filtrée). Le classement lui-même est fait par l'API.
"""

from __future__ import annotations

import math
from typing import Any

import streamlit as st

from support_agent.assistant_fichier import en_csv
from support_agent.ui import composants as ui
from support_agent.ui.client import ClientAPI, ErreurAPI
from support_agent.ui.statistiques import carte_graphique

PAR_PAGE = 25
COLONNES = [("num", "#"), ("prio", "Priority"), ("cat", "Category"), ("team", "Team"),
            ("delai", "Response time"), ("mono", "Article"), ("tech", "Technician"),
            ("msg", "Message")]


def filtrer(lignes: list[dict[str, Any]], recherche: str = "",
            priorites: list[str] | None = None, categories: list[str] | None = None,
            critiques_seuls: bool = False) -> list[dict[str, Any]]:
    """Garde l'ordre de l'API (critiques en tête) ; filtres cumulés."""
    mots = recherche.lower().split()
    resultat = []
    for x in lignes:
        texte = f"{x['text']} {x['article']} {x['groupe']} {ui.nom_categorie(x['categorie'])}"
        if mots and not all(m in texte.lower() for m in mots):
            continue
        if priorites and x["priorite"] not in priorites:
            continue
        if categories and x["categorie"] not in categories:
            continue
        if critiques_seuls and not x["critique"]:
            continue
        resultat.append(x)
    return resultat


def cellules(x: dict[str, Any]) -> dict[str, str]:
    prio = ui.badge_priorite(x["priorite"]) + (" " + ui.badge_critique() if x["critique"] else "")
    tech = ui.badge("Yes", "accent", "engineering") if x["technicien_requis"] else \
        '<span class="sa-muted">—</span>'
    return {"num": ui.esc(x["ligne"]), "prio": prio, "cat": ui.badge_categorie(x["categorie"]),
            "team": ui.esc(x["groupe"]), "delai": ui.esc(x["delai"]),
            "mono": ui.esc(x["article"] or "—"), "tech": tech,
            "msg": f'<span title="{ui.esc(x["text"])}">{ui.esc(x["text"])}</span>'}


def afficher(resultat: dict[str, Any], nom: str) -> None:
    r, lignes = resultat["resume"], resultat["lignes"]
    st.html(ui.kpis([
        {"label": "Tickets", "valeur": r["lignes"], "icone": "confirmation_number",
         "aide": f"in {nom}"},
        {"label": "Critical", "valeur": r["critiques"], "icone": "warning", "ton": "danger",
         "aide": "handle them first"},
        {"label": "Need a technician", "valeur": r["technicien_requis"], "icone": "engineering",
         "ton": "warning", "aide": "cannot be solved by the employee"},
        {"label": "Off-topic", "valeur": r["hors_sujet"], "icone": "block",
         "aide": "not an IT request"},
    ]))
    if r["critiques"]:
        st.html(ui.encadre(f"{r['critiques']} critical ticket(s) at the top of the list: "
                           "handle them first.", "danger", "warning"))
    gauche, droite = st.columns(2, gap="medium")
    with gauche:
        carte_graphique(r["par_categorie"], "Tickets in this file by category",
                        "Off-topic and undetermined at the bottom", "category", "f-categorie")
    with droite:
        carte_graphique(r["par_priorite"], "Tickets in this file by priority", "High → low",
                        "flag", "f-priorite", classer=False)

    with st.container(key="card-tableau"):
        st.html(ui.titre_carte("Sorted tickets", "table_rows",
                               "Critical first, then priority high → low, off-topic last"))
        recherche, critiques = st.columns([3, 1], vertical_alignment="bottom")
        texte = recherche.text_input("Search", key="f-recherche", placeholder="Search messages, "
                                     "teams, articles…", label_visibility="collapsed")
        seuls = critiques.toggle("Critical only", key="f-critiques")
        prio, cat = st.columns([1, 2])
        priorites = prio.pills("Priority", ["high", "medium", "low"], selection_mode="multi",
                               key="f-priorites", format_func=lambda p: ui.PRIORITES[p][0])
        categories = cat.pills("Category", list(r["par_categorie"]), selection_mode="multi",
                               key="f-categories", format_func=ui.nom_categorie)
        vue = filtrer(lignes, texte or "", list(priorites or []), list(categories or []), seuls)
        pages = max(1, math.ceil(len(vue) / PAR_PAGE))
        page = min(st.session_state.get("f-page", 1), pages)
        extrait = vue[(page - 1) * PAR_PAGE: page * PAR_PAGE]
        if extrait:
            st.html(ui.tableau(COLONNES, [cellules(x) for x in extrait],
                               [bool(x["critique"]) for x in extrait]))
        else:
            st.html(ui.vide("search_off", "No ticket matches these filters",
                            "Clear the search or the filters to see every ticket."))
        info, precedent, suivant = st.columns([4, 1, 1], vertical_alignment="center")
        debut = (page - 1) * PAR_PAGE + 1 if vue else 0
        info.html(f'<div class="sa-pager">Showing {debut}–{(page - 1) * PAR_PAGE + len(extrait)}'
                  f" of {len(vue)} ticket(s) · page {page} / {pages}</div>")
        if precedent.button("Previous", key="f-prec", icon=":material/chevron_left:",
                            disabled=page <= 1, width="stretch"):
            st.session_state["f-page"] = page - 1
            st.rerun()
        if suivant.button("Next", key="f-suiv", icon=":material/chevron_right:",
                          disabled=page >= pages, width="stretch"):
            st.session_state["f-page"] = page + 1
            st.rerun()
        with st.container(horizontal=True):
            st.download_button("Download the sorted file (CSV)", en_csv(lignes),
                               file_name=f"sorted_{nom}", mime="text/csv",
                               icon=":material/download:", type="primary")
            st.download_button(f"Export this view ({len(vue)})", en_csv(vue),
                               file_name=f"filtered_{nom}", mime="text/csv",
                               icon=":material/filter_alt:", disabled=not vue)


def onglet_fichier(client: ClientAPI) -> None:
    st.html(ui.entete("A file of tickets", "Upload a CSV of tickets: each one is classified, "
                      "then the list is sorted for technicians, critical cases first."))
    with st.container(key="card-envoi"):
        st.html(ui.titre_carte("Import a CSV file", "upload_file",
                               "A text column (text, message or description) · 2,000 rows and "
                               "2 MB at most"))
        envoi = st.file_uploader("CSV file of tickets", type=["csv"],
                                 label_visibility="collapsed")
    if envoi is not None and st.session_state.get("fichier_nom") != envoi.name:
        try:
            with st.spinner("Classifying the tickets..."):
                st.session_state.fichier_resultat = client.assist_csv(envoi.getvalue())
            st.session_state.fichier_nom, st.session_state.fichier_erreur = envoi.name, None
            st.session_state["f-page"] = 1
        except ErreurAPI as e:
            st.session_state.fichier_resultat, st.session_state.fichier_erreur = None, str(e)
            st.session_state.fichier_nom = envoi.name
    if st.session_state.get("fichier_erreur"):
        st.error(st.session_state.fichier_erreur, icon=":material/error:")
    if st.session_state.get("fichier_resultat"):
        afficher(st.session_state.fichier_resultat, st.session_state.get("fichier_nom", "x.csv"))
    elif not st.session_state.get("fichier_erreur"):
        st.html(ui.vide("table_view", "No file yet",
                        "Import a CSV to see the tickets classified and sorted here."))
