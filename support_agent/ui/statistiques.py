"""Page « Statistics » : indicateurs clés, incidents et tickets par catégorie, avis.

Choix de présentation :
- les chiffres clés sont des cartes KPI, pas des graphiques ;
- une seule série par graphique : barres horizontales d'une seule couleur (celle du thème),
  la plus grande en haut (la priorité garde son ordre naturel), valeur écrite au bout ;
- chaque graphique est dans sa carte ; une vue tableau donne les mêmes chiffres.
"""

from __future__ import annotations

from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from support_agent.ui import composants as ui
from support_agent.ui.client import ClientAPI, ErreurAPI
from support_agent.ui.style import TOKENS, Theme, theme_courant

COULEUR: dict[str, str] = {mode: TOKENS[mode]["chart"] for mode in TOKENS}  # type: ignore[index]
LIBELLES = {**ui.CATEGORIES, "high": "High", "medium": "Medium", "low": "Low"}


def _mode() -> Theme:
    try:
        return theme_courant()
    except Exception:  # pragma: no cover - hors session Streamlit
        return "light"


def _couleur() -> str:
    return COULEUR[_mode()]


def _pourcent(x: float | None) -> str:
    return "—" if x is None else f"{x:.0%}"


EN_BAS = ("INDETERMINE", "hors_sujet")  # pas des catégories IT : toujours en dernier
HAUTEUR_TITRE = 50  # px réservés au titre et aux marges
HAUTEUR_SANS_TITRE = 12
HAUTEUR_BARRE = 36  # px par barre


def barres(compteurs: dict[str, int], titre: str, classer: bool = True) -> alt.Chart | None:
    """Barres horizontales d'une seule série ; None s'il n'y a rien à montrer.

    Avec `classer`, la plus grande catégorie est en haut, mais « Undetermined » et
    « Off-topic » restent en bas quelle que soit leur taille. Sans titre (graphique placé
    dans une carte qui a déjà le sien), la place du titre n'est pas réservée.
    """
    donnees = pd.DataFrame({"cle": list(compteurs), "n": list(compteurs.values())})
    donnees = donnees[donnees["n"] > 0]
    if donnees.empty:
        return None
    donnees["libelle"] = donnees["cle"].map(LIBELLES).fillna(donnees["cle"])
    if classer:
        donnees = donnees.assign(bas=donnees["cle"].isin(EN_BAS)).sort_values(
            ["bas", "n"], ascending=[True, False], kind="stable")
    ordre = donnees["libelle"].tolist()
    t = TOKENS[_mode()]
    base = alt.Chart(donnees, title=titre or alt.Undefined).encode(
        y=alt.Y("libelle:N", sort=ordre, title=None,
                axis=alt.Axis(ticks=False, domain=False, labelColor=t["text-2"], labelFontSize=12,
                              labelPadding=8, labelLimit=160)),
        # 15 % de marge à droite : le chiffre de la plus grande barre n'est pas coupé
        x=alt.X("n:Q", title=None, axis=None,
                scale=alt.Scale(domain=[0, float(donnees["n"].max()) * 1.15])),
        tooltip=[alt.Tooltip("libelle:N", title=titre or "Item"),
                 alt.Tooltip("n:Q", title="Count")],
    )
    corps = base.mark_bar(color=_couleur(), cornerRadiusEnd=4, height={"band": 0.62})
    # couleur du texte du thème : sinon Vega écrit en noir, invisible sur le fond sombre
    valeurs = base.mark_text(align="left", dx=5, color=t["text-2"], fontSize=12,
                             fontWeight=600).encode(text="n:Q")
    hauteur = (HAUTEUR_TITRE if titre else HAUTEUR_SANS_TITRE) + HAUTEUR_BARRE * len(donnees)
    # Streamlit ajuste le graphique à cette hauteur TITRE COMPRIS : on réserve la place du
    # titre en plus de ~36 px par barre (sinon les barres sont écrasées et des noms sautent)
    return ((corps + valeurs).properties(height=hauteur, background="transparent")
            .configure_view(strokeWidth=0)
            .configure_title(color=t["text"], fontSize=14, fontWeight=600, anchor="start"))


def carte_graphique(compteurs: dict[str, int], titre: str, sous_titre: str, icone: str,
                    cle: str, classer: bool = True) -> None:
    """Carte (en-tête + graphique) ; état vide si rien à montrer."""
    with st.container(key=f"card-{cle}"):
        st.html(ui.titre_carte(titre, icone, sous_titre))
        graphique = barres(compteurs, "", classer=classer)
        if graphique is None:
            st.info(f"{titre}: no data yet.", icon=":material/info:")
        else:
            st.altair_chart(graphique, width="stretch")


def tuiles(stats: dict[str, Any]) -> list[dict[str, Any]]:
    conv, res, tk, av = (stats["conversations"], stats["resolution"], stats["tickets"],
                         stats["avis"])
    return [
        {"label": "Conversations", "valeur": conv["total"], "icone": "forum",
         "aide": "Each conversation counts once"},
        {"label": "Solved by the agent", "valeur": _pourcent(res["taux"]), "icone": "auto_awesome",
         "ton": "success",
         "aide": f"{res['resolus_par_agent']} of {res['termines']} finished IT incidents"},
        {"label": "Tickets", "valeur": tk["total"], "icone": "confirmation_number",
         "ton": "danger" if tk["critiques"] else "",
         "aide": f"{tk['critiques']} critical"},
        {"label": "Helpful answers", "valeur": _pourcent(av["taux_utiles"]), "icone": "thumb_up",
         "ton": "warning", "aide": f"{av['utiles']} of {av['total']} employee feedbacks"},
    ]


def tuiles_gestion(tk: dict[str, Any]) -> list[dict[str, Any]]:
    """T24 : la file des techniciens (actifs, retard, délais, durée de résolution)."""
    sla = tk.get("sla") or {}
    duree = tk.get("resolution_moyenne_h")
    return [
        {"label": "Active tickets", "valeur": tk.get("actifs", 0), "icone": "inbox",
         "aide": f"{tk.get('non_assignes', 0)} not assigned yet"},
        {"label": "Overdue", "valeur": tk.get("en_retard", 0), "icone": "alarm",
         "ton": "danger" if tk.get("en_retard") else "",
         "aide": "Still open after the response time"},
        {"label": "Taken in time", "valeur": _pourcent(sla.get("taux")), "icone": "timer",
         "ton": "success",
         "aide": f"{sla.get('dans_les_delais', 0)} of {sla.get('pris_en_charge', 0)} picked up"},
        {"label": "Time to resolve", "valeur": "—" if duree is None else f"{duree:g} h",
         "icone": "hourglass_bottom", "ton": "warning",
         "aide": f"Average · {tk.get('rouverts', 0)} reopened"},
    ]


def afficher(stats: dict[str, Any]) -> None:
    tk, av = stats["tickets"], stats["avis"]
    st.html(ui.kpis(tuiles(stats)))
    if tk["total"]:
        st.html(ui.kpis(tuiles_gestion(tk)))
    if tk["critiques"]:
        statuts = " · ".join(f"{ui.STATUTS.get(k, (k,))[0]} {v}"
                             for k, v in tk["par_statut"].items() if v)
        st.html(ui.encadre(f"{tk['critiques']} critical ticket(s) · {statuts}", "danger",
                           "warning"))

    gauche, droite = st.columns(2, gap="medium")
    with gauche:
        carte_graphique(tk["par_categorie"], "Tickets by category",
                        "Tickets created after escalation", "confirmation_number", "tickets")
    with droite:
        carte_graphique(stats["incidents_par_categorie"], "Incidents by category",
                        "Every IT conversation, solved or not", "bar_chart", "incidents")
    gauche, droite = st.columns([3, 2], gap="medium")
    with gauche:
        carte_graphique(tk["par_priorite"], "Tickets by priority", "High → low", "flag",
                        "priorite", classer=False)
    with droite, st.container(key="card-avis"):
        st.html(ui.titre_carte("Latest feedback", "reviews", "Comments left by employees"))
        if av["derniers_commentaires"]:
            for a in av["derniers_commentaires"]:
                icone, ton = ("thumb_up", "success") if a["utile"] else ("thumb_down", "danger")
                st.html(f'<div style="display:flex;gap:.6rem;align-items:flex-start;'
                        f'padding:.45rem 0;border-bottom:1px solid var(--sa-border)">'
                        f'{ui.badge("", ton, icone)}<div style="flex:1;font-size:.875rem">'
                        f'{ui.esc(a["commentaire"])}<div class="sa-card-sub">'
                        f'{ui.esc(LIBELLES.get(a["categorie"] or "", a["categorie"] or "—"))}'
                        "</div></div></div>")
        else:
            st.html(ui.vide("rate_review", "No comments yet",
                            "Employees can leave one at the end of a conversation."))

    with st.expander("Data table", icon=":material/table_rows:"):
        lignes = [("Tickets", LIBELLES.get(k, k), v) for k, v in tk["par_categorie"].items()]
        lignes += [("Incidents", LIBELLES.get(k, k), v)
                   for k, v in stats["incidents_par_categorie"].items()]
        lignes += [("Tickets by priority", LIBELLES.get(k, k), v)
                   for k, v in tk["par_priorite"].items()]
        lignes += [("Tickets by team", k, v) for k, v in tk["par_groupe"].items()]
        # tableau HTML (et non st.dataframe) : il suit le thème clair ou sombre
        st.html(ui.tableau([("table", "Table"), ("item", "Item"), ("num", "Count")],
                           [{"table": ui.esc(a), "item": ui.esc(b), "num": ui.esc(c)}
                            for a, b, c in lignes]))


def onglet_statistiques(client: ClientAPI) -> None:
    gauche, droite = st.columns([5, 1], vertical_alignment="bottom")
    gauche.html(ui.entete("Statistics", "How the assistant performs: resolution, tickets "
                          "and employee feedback."))
    if droite.button("Refresh", key="stats-rafraichir", icon=":material/refresh:", width="stretch"):
        st.session_state.pop("stats", None)
    if "stats" not in st.session_state:
        try:
            st.session_state.stats = client.stats()
        except ErreurAPI as e:
            st.error(str(e), icon=":material/error:")
            return
    afficher(st.session_state.stats)
