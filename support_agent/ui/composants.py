"""Composants visuels (T18) : fonctions pures qui renvoient du HTML à classes `sa-*`.

Tout texte venu de l'utilisateur, de l'API ou d'un fichier passe par `esc()` : aucune balise
ne peut être injectée. Le style est dans `style.py` ; ici, seulement la structure.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable, Sequence
from typing import Any

# Libellés anglais des catégories et priorités (clés de l'API -> interface)
CATEGORIES = {"compte_acces": "Accounts & access", "facturation": "Billing",
              "logiciel": "Software", "materiel": "Hardware", "panne_service": "Outage",
              "reseau": "Network", "securite": "Security", "INDETERMINE": "Undetermined",
              "hors_sujet": "Off-topic"}
ICONES_CATEGORIES = {"compte_acces": "key", "facturation": "receipt_long", "logiciel": "apps",
                     "materiel": "devices", "panne_service": "cloud_off", "reseau": "lan",
                     "securite": "shield", "INDETERMINE": "help", "hors_sujet": "block"}
PRIORITES = {"high": ("High", "danger"), "medium": ("Medium", "warning"), "low": ("Low", "success")}
STATUTS = {"ouvert": ("Open", "warning", "radio_button_unchecked"),
           "en_cours": ("In progress", "accent", "progress_activity"),
           "resolu": ("Resolved", "success", "check_circle"),
           "ferme": ("Closed", "neutral", "lock")}
ORDRE_STATUTS = ["ouvert", "en_cours", "resolu", "ferme"]
MOTIFS = {"cas_critique": "Critical incident: sent to a technician right away",
          "article_exige_technicien": "This request needs a technician",
          "non_resolu_apres_essais": "Not solved after the suggested solutions",
          "demande_utilisateur": "You asked to talk to a technician",
          "categorie_indeterminee": "The problem could not be classified with confidence"}
TONS = {"neutral", "accent", "success", "warning", "danger"}


def esc(texte: Any) -> str:
    return html.escape("" if texte is None else str(texte), quote=True)


def ic(nom: str, classe: str = "") -> str:
    """Icône Material Symbols (police livrée avec Streamlit, aucun téléchargement)."""
    propre = re.sub(r"[^a-z0-9_]", "", nom.lower())
    classes = f"sa-ic {esc(classe)}" if classe else "sa-ic"
    return f'<span class="{classes}" aria-hidden="true">{propre}</span>'


def nom_categorie(cle: str | None) -> str:
    return CATEGORIES.get(cle or "", cle or "—")


def badge(texte: str, ton: str = "neutral", icone: str | None = None, point: bool = False) -> str:
    ton = ton if ton in TONS else "neutral"
    debut = ic(icone) if icone else ('<span class="sa-dot"></span>' if point else "")
    return f'<span class="sa-badge {ton}">{debut}{esc(texte)}</span>'


def badge_priorite(priorite: str | None) -> str:
    libelle, ton = PRIORITES.get(priorite or "", (priorite or "—", "neutral"))
    return badge(libelle, ton, point=True)


def badge_statut(statut: str) -> str:
    libelle, ton, icone = STATUTS.get(statut, (statut, "neutral", "help"))
    return badge(libelle, ton, icone)


def badge_categorie(cle: str | None) -> str:
    return badge(nom_categorie(cle), "accent", ICONES_CATEGORIES.get(cle or "", "label"))


def badge_critique() -> str:
    return badge("Critical", "danger", "warning")


def lier(texte_echappe: str) -> str:
    """Rend cliquables les adresses http(s) d'un texte DÉJÀ échappé."""
    return re.sub(r"(https?://[^\s<>&\"']+[^\s<>&\"'.,;:!?)])",
                  r'<a href="\1" target="_blank" rel="noopener noreferrer">\1</a>', texte_echappe)


# --- structure de page -------------------------------------------------------------------

def marque(sous_titre: str = "Level-1 IT support") -> str:
    return (f'<div class="sa-brand"><div class="sa-brand-mark">{ic("support_agent")}</div>'
            f'<div><div class="sa-brand-name">Support Desk</div>'
            f'<div class="sa-brand-sub">{esc(sous_titre)}</div></div></div>')


def entete(titre: str, sous_titre: str = "", rubrique: str = "Workspace") -> str:
    return (f'<div class="sa-page-head"><div>'
            f'<div class="sa-crumb">{esc(rubrique)} {ic("chevron_right")} {esc(titre)}</div>'
            f'<h1 class="sa-title">{esc(titre)}</h1>'
            + (f'<div class="sa-subtitle">{esc(sous_titre)}</div>' if sous_titre else "")
            + "</div></div>")


def nav_label(texte: str) -> str:
    return f'<div class="sa-nav-label">{esc(texte)}</div>'


def utilisateur(nom: str, technicien: bool) -> str:
    initiales = "".join(p[0] for p in re.split(r"[._\-\s]+", nom) if p)[:2].upper() or "?"
    role = "Technician" if technicien else "Employee"
    return (f'<div class="sa-user"><div class="sa-avatar">{esc(initiales)}</div><div>'
            f'<div class="sa-user-name">{esc(nom)}</div>'
            f'<div class="sa-user-role">{role}</div></div></div>')


def carte(titre: str, corps: str, icone: str | None = None, sous_titre: str = "",
          droite: str = "") -> str:
    """Carte simple : en-tête (icône, titre, sous-titre, élément à droite) et corps HTML."""
    return (f'<div class="sa-card"><div class="sa-card-head"><div>'
            f'<div class="sa-card-title">{ic(icone) if icone else ""}{esc(titre)}</div>'
            + (f'<div class="sa-card-sub">{esc(sous_titre)}</div>' if sous_titre else "")
            + f"</div>{droite}</div>{corps}</div>")


def titre_carte(titre: str, icone: str | None = None, sous_titre: str = "") -> str:
    """En-tête seul, pour une carte Streamlit (`st.container(key="card-...")`)."""
    return (f'<div class="sa-card-head" style="margin-bottom:.35rem"><div>'
            f'<div class="sa-card-title">{ic(icone) if icone else ""}{esc(titre)}</div>'
            + (f'<div class="sa-card-sub">{esc(sous_titre)}</div>' if sous_titre else "")
            + "</div></div>")


def kpis(tuiles: Iterable[dict[str, Any]]) -> str:
    """Tuiles d'indicateurs : label, valeur, aide (facultative), icône, ton."""
    morceaux = []
    for t in tuiles:
        ton = t.get("ton", "")
        morceaux.append(
            f'<div class="sa-kpi"><div class="sa-kpi-top"><span class="sa-kpi-label">'
            f'{esc(t["label"])}</span><span class="sa-kpi-icon {esc(ton)}">'
            f'{ic(t.get("icone", "insights"))}</span></div>'
            f'<div class="sa-kpi-value">{esc(t["valeur"])}</div>'
            + (f'<div class="sa-kpi-hint">{esc(t["aide"])}</div>' if t.get("aide") else "")
            + "</div>")
    return f'<div class="sa-kpis">{"".join(morceaux)}</div>'


def vide(icone: str, titre: str, texte: str = "") -> str:
    return (f'<div class="sa-empty">{ic(icone)}<div class="sa-empty-title">{esc(titre)}</div>'
            f'<div class="sa-empty-text">{esc(texte)}</div></div>')


def encadre(texte: str, ton: str = "info", icone: str = "info") -> str:
    ton = ton if ton in {"info", "danger", "success", "warning"} else "info"
    classe = "" if ton == "warning" else ton
    return (f'<div class="sa-callout {classe}" style="margin:0">{ic(icone)}'
            f"<div>{lier(esc(texte))}</div></div>")


# --- conversation ------------------------------------------------------------------------

_ETAPE = re.compile(r"^\s*\d+\.\s+(.*)$")
_TECHNICIEN = re.compile(r"^\(A technician is needed if:\s*(.*)\)$")
_INTRO_ARTICLE = re.compile(r"\s*\((KB-[A-Z]+-\d+)(?:,\s*([^)]*))?\)\s*:?\s*$")


def message_agent(texte: str, article: dict[str, Any] | None = None, meta: str = "") -> str:
    """Message de l'agent : paragraphes ; étapes numérotées et condition d'escalade mises en
    forme dans une carte « solution » (avec l'article de la base de connaissances)."""
    avant: list[str] = []
    etapes: list[str] = []
    apres: list[str] = []
    condition = ""
    for ligne in texte.splitlines():
        if (m := _ETAPE.match(ligne)) and not apres:
            etapes.append(m.group(1))
        elif m := _TECHNICIEN.match(ligne.strip()):
            condition = m.group(1)
        elif ligne.strip():
            (apres if etapes else avant).append(ligne.strip())
    corps = ""
    titre_article = id_article = ""
    if avant and (m := _INTRO_ARTICLE.search(avant[-1])):
        avant[-1] = avant[-1][:m.start()].rstrip(" :") + ":"
        id_article, titre_article = m.group(1), m.group(2) or ""
    corps += "".join(f"<p>{lier(esc(p))}</p>" for p in avant)
    if etapes:
        ident = (article or {}).get("id") or id_article
        titre = (article or {}).get("titre") or titre_article or "Suggested steps"
        corps += ('<div class="sa-solution"><div class="sa-solution-head">'
                  + ic("menu_book")
                  + (f'<span class="sa-kb">{esc(ident)}</span>' if ident else "")
                  + f'<span class="sa-sol-title">{esc(titre)}</span></div><ol class="sa-steps">'
                  + "".join(f"<li><div>{lier(esc(e))}</div></li>" for e in etapes) + "</ol>"
                  + (f'<div class="sa-callout">{ic("engineering")}<div><b>A technician is '
                     f"needed if:</b> {lier(esc(condition))}</div></div>" if condition else "")
                  + "</div>")
    elif condition:
        corps += encadre(f"A technician is needed if: {condition}", "warning", "engineering")
    corps += "".join(f"<p>{lier(esc(p))}</p>" for p in apres)
    return (f'<div class="sa-msg"><div class="sa-bot-avatar">{ic("support_agent")}</div>'
            f'<div class="sa-bot"><div class="sa-bot-name">Support assistant '
            f'<span class="sa-muted">· AI</span></div>'
            f'<div class="sa-bot-text">{corps}</div>{meta}</div></div>')


def message_utilisateur(texte: str) -> str:
    return (f'<div class="sa-msg sa-msg-user"><div class="sa-bubble-user">{esc(texte)}</div>'
            "</div>")


def fil(messages: Sequence[str]) -> str:
    return f'<div class="sa-thread">{"".join(messages)}</div>'


def meta_prediction(prediction: dict[str, Any] | None, tentative: int = 0) -> str:
    """Ce que l'agent a compris : catégorie, confiance, priorité, critique, tentative."""
    p = prediction or {}
    if not p:
        return ""
    confiance = max(0.0, min(1.0, float(p.get("confiance") or 0)))
    morceaux = [badge_categorie(p.get("categorie")),
                f'<span class="sa-conf" title="Model confidence"><span class="sa-conf-bar">'
                f'<i style="width:{confiance * 100:.0f}%"></i></span>{confiance:.0%}</span>',
                badge_priorite(p.get("priorite"))]
    if p.get("critique"):
        morceaux.append(badge_critique())
    if tentative:
        morceaux.append(badge(f"Attempt {tentative}", "neutral", "replay"))
    return f'<div class="sa-meta">{"".join(morceaux)}</div>'


# T25 : d'où vient la réponse de l'agent
REPLIS = {"abstention": "The knowledge base has no precise answer: here is the closest "
                        "validated article.",
          "indisponible": "The AI assistant is not available: here is the validated article.",
          "refus": "The generated answer did not pass the safety checks: here is the "
                   "validated article.",
          "injection": "Your message contains instructions for the assistant: they were "
                       "ignored, here is the validated article."}


def sources_reponse(sources: Sequence[dict[str, Any]], generation: str) -> str:
    """Sous la réponse : documents cités (réponse générée) ou raison du repli sur l'article."""
    if generation == "reponse" and sources:
        puces = "".join(
            f'<span class="sa-chip" title="{esc(s.get("section", ""))}">'
            f'<b>{esc(s.get("doc_id"))}</b>&nbsp;{esc(s.get("titre", ""))}</span>'
            for s in sources)
        return (f'<div class="sa-meta">{badge("AI answer", "accent", "auto_awesome")}'
                f'<span class="sa-muted">Grounded in {len(sources)} source'
                f'{"s" if len(sources) > 1 else ""}:</span>{puces}</div>')
    if generation in REPLIS:
        return (f'<div class="sa-meta">{badge("Validated article", "neutral", "verified")}'
                f'<span class="sa-muted">{esc(REPLIS[generation])}</span></div>')
    return ""


def accueil_chat(nom: str) -> str:
    return (f'<div class="sa-hero"><div class="sa-hero-icon">{ic("support_agent")}</div>'
            f"<h2>How can I help you today, {esc(nom)}?</h2>"
            "<p>Describe your IT problem in English. I suggest validated solutions and open a "
            "ticket for a technician when needed.</p></div>")


# --- tickets ----------------------------------------------------------------------------

def _champ(label: str, valeur: str, icone: str, brut: bool = False) -> str:
    return (f'<div class="sa-field"><div class="sa-field-label">{ic(icone)}{esc(label)}</div>'
            f'<div class="sa-field-value">{valeur if brut else esc(valeur)}</div></div>')


def _articles(articles: Sequence[str]) -> str:
    if not articles:
        return '<span class="sa-muted">None</span>'
    return "".join(f'<span class="sa-chip">{esc(a)}</span>' for a in articles)


def brouillon_ticket(b: dict[str, Any]) -> str:
    critique = badge_critique() if b.get("critique") else ""
    return (
        '<div class="sa-card"><div class="sa-ticket-head"><div class="sa-card-title">'
        f'{ic("confirmation_number")}Ticket draft</div><div class="sa-badges">{critique}'
        f'{badge("Not submitted", "neutral", "edit_note")}</div></div>'
        '<div class="sa-card-sub" style="margin-top:.25rem">Prepared by the assistant from '
        "your conversation. Nothing is sent until you confirm.</div>"
        '<div class="sa-section-label">Classification</div>'
        '<div class="sa-fields" style="margin-top:0">'
        + _champ("Category", badge_categorie(b.get("categorie")), "category", brut=True)
        + _champ("Priority", badge_priorite(b.get("priorite")), "flag", brut=True)
        + _champ("Team", str(b.get("groupe", "—")), "groups")
        + _champ("Response time", str(b.get("delai", "—")), "schedule")
        + '</div><div class="sa-section-label">Context</div>'
        '<div class="sa-fields" style="margin-top:0">'
        + _champ("Reason", MOTIFS.get(b.get("motif") or "", b.get("motif") or "—"), "info")
        + _champ("Articles tried", _articles(b.get("articles_essayes") or []), "menu_book",
                 brut=True)
        + "</div>" + _resume_et_faits(b)
        + '<div class="sa-section-label">Description</div>'
        f'<div class="sa-quote">{esc(b.get("description", ""))}</div></div>')


# T24 : faits extraits de la conversation (LLM en sortie structurée, sinon règles)
FAITS = {"appareil": ("Device or app", "devices"),
         "message_erreur": ("Error message", "error"),
         "depuis": ("Since", "event"),
         "personnes_touchees": ("People affected", "group"),
         "deja_essaye": ("Already tried", "checklist")}
PERSONNES = {"moi": "Only me", "plusieurs": "Several colleagues",
             "tout_le_monde": "Everybody"}


def details_ticket(details: dict[str, Any]) -> str:
    champs = []
    for cle, (libelle, icone) in FAITS.items():
        valeur = details.get(cle)
        if not valeur:
            continue
        if cle == "deja_essaye":
            champs.append(_champ(libelle, "".join(f'<span class="sa-chip">{esc(e)}</span>'
                                                  for e in valeur), icone, brut=True))
        else:
            champs.append(_champ(libelle, PERSONNES.get(str(valeur), str(valeur)), icone))
    return f'<div class="sa-fields" style="margin-top:0">{"".join(champs)}</div>' if champs else ""


def _resume_et_faits(b: dict[str, Any]) -> str:
    if not b.get("resume"):
        return ""
    source = (badge("AI-drafted", "accent", "auto_awesome")
              if b.get("source_resume") == "llm" else "")
    return ('<div class="sa-section-label">Summary</div>'
            f'<div style="display:flex;gap:.5rem;align-items:center;flex-wrap:wrap">'
            f'<b>{esc(b["resume"])}</b>{source}</div>'
            + details_ticket(b.get("details") or {}))


def badge_retard() -> str:
    return badge("Overdue", "danger", "alarm")


ACTIONS_HISTORIQUE = {"creation": ("Created", "add_circle"),
                      "statut": ("Status changed", "swap_horiz"),
                      "assignation": ("Assigned", "person"),
                      "note": ("Technician note", "engineering"),
                      "commentaire": ("Comment", "chat"),
                      "reouverture": ("Reopened by the employee", "replay")}


def historique(evenements: Sequence[dict[str, Any]]) -> str:
    """Journal du ticket, le plus récent en haut : qui, quand, quoi."""
    if not evenements:
        return '<span class="sa-muted">No history yet</span>'
    lignes = []
    for e in reversed(evenements):
        libelle, icone = ACTIONS_HISTORIQUE.get(e.get("action", ""), (e.get("action"), "info"))
        quoi = esc(libelle)
        if e.get("action") in {"statut", "reouverture"} and e.get("vers"):
            quoi += f" : {esc(STATUTS.get(e.get('de', ''), (e.get('de'),))[0] or '—')} → "
            quoi += esc(STATUTS.get(e["vers"], (e["vers"],))[0])
        elif e.get("action") == "assignation":
            quoi = f"Assigned to {esc(e.get('vers') or 'nobody (back in the queue)')}"
        texte = f'<div class="sa-quote" style="margin-top:.3rem">{esc(e["texte"])}</div>' \
            if e.get("texte") else ""
        lignes.append(
            f'<div style="display:flex;gap:.6rem;padding:.5rem 0;'
            f'border-bottom:1px solid var(--sa-border)">{ic(icone)}<div style="flex:1">'
            f'<div><b>{quoi}</b></div><div class="sa-card-sub">{esc(_date(e.get("date")))}'
            f' · {esc(e.get("auteur") or "—")}</div>{texte}</div></div>')
    return "".join(lignes)


def ticket_cree(t: dict[str, Any]) -> str:
    return (
        '<div class="sa-card"><div class="sa-success-hero">'
        f'<div class="sa-success-icon">{ic("check")}</div><div>'
        '<div class="sa-card-sub">Ticket created</div>'
        f'<div class="sa-ticket-id">{esc(t.get("id"))}</div></div>'
        f'<div style="margin-left:auto">{badge_statut("ouvert")}</div></div>'
        '<div class="sa-fields">'
        + _champ("Team", str(t.get("groupe", "—")), "groups")
        + _champ("Response time", str(t.get("delai", "—")), "schedule")
        + (_champ("Priority", badge_priorite(t.get("priorite")), "flag", brut=True)
           if t.get("priorite") else "")
        + '</div><div style="margin-top:.85rem">'
        + encadre("Keep this number: you can follow the ticket in « Track a ticket ».",
                  "success", "bookmark")
        + "</div></div>")


def chronologie(statut: str) -> str:
    """Open → In progress → Resolved → Closed, l'étape courante mise en valeur."""
    rang = ORDRE_STATUTS.index(statut) if statut in ORDRE_STATUTS else 0
    morceaux = []
    for i, cle in enumerate(ORDRE_STATUTS):
        libelle, _, icone = STATUTS[cle]
        etat = "done" if i < rang or (i == rang and cle == "ferme") else (
            "current" if i == rang else "")
        if i:
            morceaux.append(f'<div class="sa-tl-line {"done" if i <= rang else ""}"></div>')
        morceaux.append(f'<div class="sa-tl-step {etat}"><div class="sa-tl-dot">'
                        f'{ic("check" if etat == "done" else icone)}</div>{esc(libelle)}</div>')
    return f'<div class="sa-timeline">{"".join(morceaux)}</div>'


def _date(iso: str | None) -> str:
    return (iso or "—").replace("T", " ")[:16]


def suivi_ticket(t: dict[str, Any]) -> str:
    badges = (badge_statut(t["statut"]) + (badge_critique() if t.get("critique") else "")
              + (badge_retard() if t.get("en_retard") else ""))
    entete_ticket = (
        '<div class="sa-card"><div class="sa-ticket-head"><div>'
        '<div class="sa-card-sub">Ticket</div>'
        f'<div class="sa-ticket-id">{esc(t["id"])}</div>'
        + (f'<div style="font-weight:600;margin-top:.15rem">{esc(t["resume"])}</div>'
           if t.get("resume") else "")
        + f'</div><div class="sa-badges">{badges}</div></div>'
        + chronologie(t["statut"])
        + '<div class="sa-card-sub" style="margin-top:.6rem">'
        f'Created {esc(_date(t.get("cree_le")))}'
        f' · updated {esc(_date(t.get("maj_le")))}</div></div>')
    infos = ('<div class="sa-grid sa-grid-4" style="margin-top:.85rem">'
             + _champ("Priority", badge_priorite(t.get("priorite")), "flag", brut=True)
             + _champ("Team", str(t.get("groupe", "—")), "groups")
             + _champ("Response time", str(t.get("delai", "—")), "schedule")
             + _champ("Category", badge_categorie(t.get("categorie")), "category", brut=True)
             + _champ("Assigned to", str(t.get("assigne") or "Not assigned yet"), "person")
             + _champ("Due by", _date(t.get("echeance")), "alarm")
             + "</div>")
    alerte = (f'<div style="margin-top:.85rem">'
              f'{encadre("Critical incident: handled first.", "danger", "warning")}</div>'
              if t.get("critique") else "")
    faits = details_ticket(t.get("details") or {})
    description = carte("Description",
                        f'<div class="sa-quote">{esc(t.get("description"))}</div>'
                        + (f'<div class="sa-section-label">Facts</div>{faits}' if faits else "")
                        + '<div class="sa-section-label">Articles tried</div>'
                        f'{_articles(t.get("articles_essayes") or [])}'
                        '<div class="sa-section-label">Reason</div><div>'
                        f'{esc(MOTIFS.get(t.get("motif") or "", t.get("motif") or "—"))}</div>',
                        "description")
    note = ""
    if t.get("note"):
        note = carte("Technician note", f'<div class="sa-quote">{esc(t["note"])}</div>',
                     "engineering")
    journal = carte("History", historique(t.get("historique") or []), "history",
                    "Every change, with its date and author")
    return (entete_ticket + alerte + infos
            + f'<div class="sa-grid {"sa-grid-2" if note else ""}" style="margin-top:.85rem">'
            + description + note + "</div>"
            + f'<div style="margin-top:.85rem">{journal}</div>')


# --- tableau -----------------------------------------------------------------------------

def tableau(colonnes: Sequence[tuple[str, str]], lignes: Sequence[dict[str, str]],
            critiques: Sequence[bool] | None = None) -> str:
    """Tableau HTML. `colonnes` : (clé, titre) ; les cellules sont du HTML déjà sûr, produit
    par les fonctions de ce module ou passé par `esc()`. La clé sert de classe de colonne."""
    tete = "".join(f"<th>{esc(t)}</th>" for _, t in colonnes)
    corps = []
    for i, ligne in enumerate(lignes):
        classe = ' class="critique"' if critiques and critiques[i] else ""
        cellules = "".join(f'<td class="{esc(cle)}">{ligne.get(cle, "")}</td>'
                           for cle, _ in colonnes)
        corps.append(f"<tr{classe}>{cellules}</tr>")
    return (f'<div class="sa-table-wrap"><table class="sa-table"><thead><tr>{tete}</tr></thead>'
            f'<tbody>{"".join(corps)}</tbody></table></div>')


# --- connexion ---------------------------------------------------------------------------

# Chiffres de l'écran de connexion : ceux de la mesure FINALE sur le jeu indépendant (T12,
# models/eval_independant.json), jamais ceux de la validation ; vérifiés par un test.
CHIFFRES_CONNEXION = (("57", "KB articles"), ("0.82", "F1 on unseen tickets"),
                      ("97%", "right article in top 3"))


def panneau_connexion() -> str:
    def atout(icone: str, titre: str, texte: str) -> str:
        return (f'<div class="sa-feature">{ic(icone)}<div><b>{esc(titre)}</b>'
                f'<span class="sa-ft">{esc(texte)}</span></div></div>')

    return (
        '<div class="sa-login-panel">'
        + marque("AI-assisted IT support")
        + "<h1>Level-1 IT support,<br>solved in minutes.</h1>"
        "<p>Describe the problem in plain English. The assistant classifies it, suggests "
        "validated solutions and hands critical cases to a technician.</p>"
        + atout("auto_awesome", "Validated answers", "Every solution comes from a reviewed "
                "knowledge-base article.")
        + atout("priority_high", "Critical cases first", "Security incidents and outages go "
                "straight to a technician.")
        + atout("confirmation_number", "Tickets with context", "Drafted for you, created only "
                "after you confirm.")
        + '<div class="sa-login-stats">'
        + "".join(f"<div><b>{esc(valeur)}</b><span>{esc(libelle)}</span></div>"
                  for valeur, libelle in CHIFFRES_CONNEXION)
        + "</div></div>")
