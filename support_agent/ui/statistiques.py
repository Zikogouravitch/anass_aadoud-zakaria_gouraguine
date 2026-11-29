"""Onglet « Statistics » : chiffres clés, incidents et tickets par catégorie, avis.

Choix de présentation (guide dataviz du projet) :
- les chiffres clés sont des tuiles, pas des graphiques ;
- une seule série par graphique : barres horizontales d'une seule couleur, la plus grande
  en haut (la priorité garde son ordre naturel), valeur écrite au bout, info-bulle ;
- le rouge est réservé aux statuts : il ne sert pas à « high » ;
- une vue tableau donne les mêmes chiffres pour l'accessibilité.
"""

from __future__ import annotations

from typing import Any

import altair as alt
import pandas as pd
import streamlit as st

from support_agent.ui.client import ClientAPI, ErreurAPI

COULEUR = {"light": "#2a78d6", "dark": "#3987e5"}  # validée (contraste, clarté) dans les 2 modes
LIBELLES = {"compte_acces": "Accounts & access", "facturation": "Billing",
            "logiciel": "Software", "materiel": "Hardware", "panne_service": "Outage",
            "reseau": "Network", "securite": "Security", "INDETERMINE": "Undetermined",
            "hors_sujet": "Off-topic",
            "high": "High", "medium": "Medium", "low": "Low"}


def _couleur() -> str:
    try:
        return COULEUR["dark" if st.context.theme.type == "dark" else "light"]
    except AttributeError:  # pragma: no cover - versions sans st.context.theme
        return COULEUR["light"]


def _pourcent(x: float | None) -> str:
    return "—" if x is None else f"{x:.0%}"


EN_BAS = ("INDETERMINE", "hors_sujet")  # pas des catégories IT : toujours en dernier
HAUTEUR_TITRE = 50  # px réservés au titre et aux marges
HAUTEUR_BARRE = 36  # px par barre


def barres(compteurs: dict[str, int], titre: str, classer: bool = True) -> alt.Chart | None:
    """Barres horizontales d'une seule série ; None s'il n'y a rien à montrer.

    Avec `classer`, la plus grande catégorie est en haut, mais « Undetermined » et
    « Off-topic » restent en bas quelle que soit leur taille.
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
    base = alt.Chart(donnees, title=titre).encode(
        y=alt.Y("libelle:N", sort=ordre, title=None, axis=alt.Axis(ticks=False, domain=False)),
        # 15 % de marge à droite : le chiffre de la plus grande barre n'est pas coupé
        x=alt.X("n:Q", title=None, axis=None,
                scale=alt.Scale(domain=[0, float(donnees["n"].max()) * 1.15])),
        tooltip=[alt.Tooltip("libelle:N", title=titre), alt.Tooltip("n:Q", title="Count")],
    )
    corps = base.mark_bar(color=_couleur(), cornerRadiusEnd=4, height={"band": 0.6})
    valeurs = base.mark_text(align="left", dx=4).encode(text="n:Q")
    # Streamlit ajuste le graphique à cette hauteur TITRE COMPRIS : on réserve la place du
    # titre en plus de ~36 px par barre (sinon les barres sont écrasées et des noms sautent)
    return ((corps + valeurs).properties(height=HAUTEUR_TITRE + HAUTEUR_BARRE * len(donnees))
            .configure_view(strokeWidth=0))  # pas de cadre autour du graphique


def afficher(stats: dict[str, Any]) -> None:
    conv, res, tk, av = stats["conversations"], stats["resolution"], stats["tickets"], \
        stats["avis"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Conversations", conv["total"], help="Each conversation counts once.")
    c2.metric("Solved by the agent", _pourcent(res["taux"]),
              help=f"{res['resolus_par_agent']} of {res['termines']} finished IT incidents "
                   "were solved without a technician.")
    c3.metric("Tickets", tk["total"], help=f"{tk['critiques']} critical")
    c4.metric("Helpful answers", _pourcent(av["taux_utiles"]),
              help=f"{av['utiles']} of {av['total']} employee feedbacks")
    if tk["critiques"]:
        st.caption(f"⚠️ {tk['critiques']} critical ticket(s) · "
                   + " · ".join(f"{k} {v}" for k, v in tk["par_statut"].items() if v))

    gauche, droite = st.columns(2)
    for colonne, compteurs, titre in (
            (gauche, tk["par_categorie"], "Tickets by category"),
            (droite, stats["incidents_par_categorie"], "Incidents by category")):
        graphique = barres(compteurs, titre)
        if graphique is None:
            colonne.info(f"{titre}: no data yet.")
        else:
            colonne.altair_chart(graphique, width="stretch")
    priorite = barres(tk["par_priorite"], "Tickets by priority", classer=False)
    if priorite is not None:
        st.altair_chart(priorite, width="stretch")

    if av["derniers_commentaires"]:
        st.subheader("Latest feedback")
        for a in av["derniers_commentaires"]:
            st.write(f"{'👍' if a['utile'] else '👎'} {a['commentaire']}  "
                     f"· {LIBELLES.get(a['categorie'] or '', a['categorie'] or '—')}")

    with st.expander("Data table"):
        lignes = [("Tickets", LIBELLES.get(k, k), v) for k, v in tk["par_categorie"].items()]
        lignes += [("Incidents", LIBELLES.get(k, k), v)
                   for k, v in stats["incidents_par_categorie"].items()]
        lignes += [("Tickets by priority", LIBELLES.get(k, k), v)
                   for k, v in tk["par_priorite"].items()]
        lignes += [("Tickets by team", k, v) for k, v in tk["par_groupe"].items()]
        st.dataframe(pd.DataFrame(lignes, columns=["Table", "Item", "Count"]),
                     hide_index=True, width="stretch")


def onglet_statistiques(client: ClientAPI) -> None:
    if st.button("↻ Refresh", key="stats-rafraichir"):
        st.session_state.pop("stats", None)
    if "stats" not in st.session_state:
        try:
            st.session_state.stats = client.stats()
        except ErreurAPI as e:
            st.error(str(e))
            return
    afficher(st.session_state.stats)
