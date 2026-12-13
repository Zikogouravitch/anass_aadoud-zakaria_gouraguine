"""Système de design de l'interface (T18) : tokens clair / sombre et feuille de style unique.

Tout le style de l'application est ici : les autres modules n'écrivent que des classes
`sa-*` (voir `composants.py`) ou des conteneurs nommés (`st.container(key="card-...")`).

Le thème est choisi par l'utilisateur (bouton de la barre latérale ou de l'écran de
connexion). Le changement est immédiat (réexécution Streamlit) et mémorisé dans un cookie
`sa_theme` : il est relu à la session suivante, même après une déconnexion.
"""

from __future__ import annotations

from typing import Literal

import streamlit as st

Theme = Literal["light", "dark"]
COOKIE = "sa_theme"

# Couleurs : contrastes vérifiés par tests/test_design.py (WCAG AA ou mieux).
TOKENS: dict[Theme, dict[str, str]] = {
    "light": {
        "bg": "#f5f6f8",            # fond gris très clair
        "surface": "#ffffff",       # cartes
        "surface-2": "#f8f9fb",     # en-têtes de tableaux, champs
        "surface-3": "#eef0f4",     # survol
        "sidebar": "#fbfbfc",
        "border": "#e4e7ec",
        "border-strong": "#d0d5dd",
        "text": "#101828",
        "text-2": "#475467",
        "text-3": "#667085",
        "accent": "#5b5bd6",        # boutons principaux (texte blanc 5,4:1)
        "accent-hover": "#4f4fc4",
        "accent-text": "#4646b8",   # texte accentué sur fond clair
        "accent-soft": "#eeeffd",
        "accent-ring": "rgba(91, 91, 214, 0.28)",
        "success": "#067647",
        "success-soft": "#ecfdf3",
        "warning": "#b54708",
        "warning-soft": "#fffaeb",
        "danger": "#c01048",
        "danger-soft": "#fff1f3",
        "neutral-soft": "#f2f4f7",
        "chart": "#5b5bd6",
        "shadow-sm": "0 1px 2px rgba(16, 24, 40, 0.05)",
        "shadow-md": "0 4px 12px -2px rgba(16, 24, 40, 0.08), 0 2px 4px -2px rgba(16, 24, 40, 0.04)",
        "user-bubble": "#5b5bd6",
        "user-text": "#ffffff",
    },
    "dark": {
        "bg": "#0c0e13",            # fond sombre
        "surface": "#14171f",       # surfaces un peu plus claires
        "surface-2": "#191d27",
        "surface-3": "#212634",
        "sidebar": "#101219",
        "border": "#252a37",
        "border-strong": "#323848",
        "text": "#ebedf2",
        "text-2": "#aab1c0",
        "text-3": "#8a92a3",
        "accent": "#5b5bd6",
        "accent-hover": "#6a6ae0",
        "accent-text": "#a5a8f6",
        "accent-soft": "#1f2140",
        "accent-ring": "rgba(124, 127, 242, 0.35)",
        "success": "#47cd89",
        "success-soft": "#0f2a1e",
        "warning": "#fdb022",
        "warning-soft": "#2e2210",
        "danger": "#fd6f8e",
        "danger-soft": "#33141c",
        "neutral-soft": "#1d2230",
        "chart": "#7c7ff2",
        "shadow-sm": "0 1px 2px rgba(0, 0, 0, 0.4)",
        "shadow-md": "0 8px 20px -6px rgba(0, 0, 0, 0.55)",
        "user-bubble": "#3d3fa8",
        "user-text": "#ffffff",
    },
}

POLICE = ('"Inter", "Segoe UI Variable Text", "Segoe UI", system-ui, -apple-system, '
          'BlinkMacSystemFont, Roboto, "Helvetica Neue", Arial, sans-serif')
POLICE_MONO = '"JetBrains Mono", "Cascadia Code", "SFMono-Regular", Consolas, monospace'


def theme_courant() -> Theme:
    """Thème de la session ; à la 1re exécution, celui du cookie (sinon clair)."""
    if "theme" not in st.session_state:
        try:
            cookie = st.context.cookies.get(COOKIE)
        except Exception:  # pragma: no cover - hors d'une vraie session (tests, bare mode)
            cookie = None
        st.session_state.theme = "dark" if cookie == "dark" else "light"
    return "dark" if st.session_state.theme == "dark" else "light"


def basculer_theme() -> None:
    """Rappel du bouton de thème : change tout de suite et demande d'écrire le cookie."""
    st.session_state.theme = "light" if theme_courant() == "dark" else "dark"
    st.session_state.ecrire_cookie = True


def variables(theme: Theme) -> str:
    lignes = "".join(f"--sa-{k}:{v};" for k, v in TOKENS[theme].items())
    return f":root{{{lignes}--sa-font:{POLICE};--sa-mono:{POLICE_MONO};color-scheme:{theme};}}"


CSS = """
/* ---------- base ---------- */
html, body, .stApp, [data-testid="stApp"] { background: var(--sa-bg) !important; }
.stApp, .stApp input, .stApp textarea, .stApp button, .stApp select {
  font-family: var(--sa-font); -webkit-font-smoothing: antialiased; }
.stApp { color: var(--sa-text); }
.stApp, .stApp [data-testid="stSidebar"], .sa-card, [class*="st-key-card"] {
  transition: background-color .2s ease, border-color .2s ease, color .2s ease; }
[data-testid="stMarkdownContainer"], [data-testid="stMarkdownContainer"] p,
[data-testid="stMarkdownContainer"] li { color: inherit; }
.stApp h1, .stApp h2, .stApp h3, .stApp h4 { color: var(--sa-text); letter-spacing: -0.02em; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: var(--sa-text-3) !important; }
a, a:visited { color: var(--sa-accent-text); }
::selection { background: var(--sa-accent-ring); }
*::-webkit-scrollbar { width: 10px; height: 10px; }
*::-webkit-scrollbar-thumb { background: var(--sa-border-strong); border-radius: 8px;
  border: 2px solid var(--sa-bg); }
*::-webkit-scrollbar-track { background: transparent; }

/* ---------- chrome Streamlit : masqué ---------- */
[data-testid="stHeader"] { background: transparent !important; height: 3rem; }
[data-testid="stToolbarActions"], [data-testid="stMainMenu"], [data-testid="stAppDeployButton"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"] { display: none !important; }
[data-testid="stMainBlockContainer"] { max-width: 1240px; padding: 2.25rem 2.5rem 4rem; }
[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapseButton"] button {
  color: var(--sa-text-2) !important; }

/* ---------- barre latérale ---------- */
[data-testid="stSidebar"] { background: var(--sa-sidebar) !important;
  border-right: 1px solid var(--sa-border); }
[data-testid="stSidebar"] > div:first-child { background: transparent; }
[data-testid="stSidebarUserContent"] { padding: 0 1rem 1rem; }
[data-testid="stSidebarHeader"] { padding: .75rem 1rem 0; height: 2.75rem; margin-bottom: 0; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: .5rem; }
.sa-brand { display: flex; align-items: center; gap: .65rem; padding: .25rem .4rem 1.1rem; }
.sa-brand-mark { width: 32px; height: 32px; border-radius: 8px; display: grid; place-items: center;
  background: linear-gradient(135deg, #6e6ef0, #4b4bc8); color: #fff; box-shadow: var(--sa-shadow-sm); }
.sa-brand-mark .sa-ic { font-size: 19px; }
.sa-brand-name { font-weight: 650; font-size: .95rem; color: var(--sa-text); line-height: 1.1; }
.sa-brand-sub { font-size: .75rem; color: var(--sa-text-3); }
.sa-nav-label { font-size: .6875rem; font-weight: 600; text-transform: uppercase;
  letter-spacing: .06em; color: var(--sa-text-3); padding: .9rem .55rem .35rem; }
.st-key-nav, .st-key-nav [data-testid="stVerticalBlock"] { gap: .15rem !important; }
.st-key-nav button > div, .st-key-nav button [data-testid="stMarkdownContainer"] { justify-content: flex-start !important;
  width: 100%; text-align: left; }
.st-key-nav button { width: 100%; justify-content: flex-start !important; border: 1px solid transparent !important;
  background: transparent !important; color: var(--sa-text-2) !important; box-shadow: none !important;
  padding: .45rem .6rem !important; min-height: 2.25rem; border-radius: 8px !important; font-weight: 500; }
.st-key-nav button:hover { background: var(--sa-surface-3) !important; color: var(--sa-text) !important; }
.st-key-nav button[kind="primary"], .st-key-nav [data-testid="stBaseButton-primary"] {
  background: var(--sa-accent-soft) !important; color: var(--sa-accent-text) !important; }
.st-key-nav button p { font-size: .875rem; }
.sa-user { display: flex; align-items: center; gap: .65rem; padding: .7rem .65rem; border-radius: 10px;
  background: var(--sa-surface); border: 1px solid var(--sa-border); box-shadow: var(--sa-shadow-sm); }
.sa-avatar { width: 34px; height: 34px; border-radius: 50%; display: grid; place-items: center;
  font-weight: 650; font-size: .8rem; color: var(--sa-accent-text); background: var(--sa-accent-soft);
  flex-shrink: 0; }
.sa-user-name { font-weight: 600; font-size: .875rem; color: var(--sa-text); }
.sa-user-role { font-size: .75rem; color: var(--sa-text-3); }
.st-key-compte button, .st-key-theme-login button { width: 100%; }
.st-key-compte [data-testid="stVerticalBlock"] { gap: .45rem; }

/* ---------- icônes (police Material Symbols livrée avec Streamlit) ---------- */
.sa-ic { font-family: "Material Symbols Rounded"; font-weight: normal; font-style: normal;
  font-size: 18px; line-height: 1; display: inline-block; vertical-align: middle;
  font-feature-settings: "liga"; -webkit-font-feature-settings: "liga"; user-select: none; }

/* ---------- en-tête de page ---------- */
.sa-page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 1rem;
  margin-bottom: .25rem; animation: sa-in .3s ease both; }
.sa-crumb { font-size: .8125rem; color: var(--sa-text-3); display: flex; align-items: center; gap: .35rem;
  margin-bottom: .35rem; }
.sa-title { font-size: 1.6rem; font-weight: 680; letter-spacing: -0.025em; color: var(--sa-text);
  margin: 0; line-height: 1.2; }
.sa-subtitle { color: var(--sa-text-2); font-size: .9375rem; margin-top: .3rem; }

/* ---------- cartes ---------- */
.sa-card, [class*="st-key-card"] { background: var(--sa-surface); border: 1px solid var(--sa-border);
  border-radius: 12px; box-shadow: var(--sa-shadow-sm); }
.sa-card { padding: 1.1rem 1.25rem; animation: sa-in .3s ease both; }
[class*="st-key-card"] { padding: 1.1rem 1.25rem 1.2rem; }
.sa-card-head { display: flex; align-items: center; justify-content: space-between; gap: .75rem;
  margin-bottom: .75rem; }
.sa-card-title { font-weight: 620; font-size: .9375rem; color: var(--sa-text); display: flex;
  align-items: center; gap: .45rem; }
.sa-card-title .sa-ic { color: var(--sa-text-3); font-size: 18px; }
.sa-card-sub { font-size: .8125rem; color: var(--sa-text-3); }
.sa-muted { color: var(--sa-text-3); }
.sa-grid { display: grid; gap: .75rem; }
.sa-grid-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
.sa-grid-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.sa-grid-4 { grid-template-columns: repeat(4, minmax(0, 1fr)); }

/* ---------- KPI ---------- */
.sa-kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: .85rem;
  margin: .35rem 0 .25rem; }
.sa-kpi { background: var(--sa-surface); border: 1px solid var(--sa-border); border-radius: 12px;
  padding: 1rem 1.1rem; box-shadow: var(--sa-shadow-sm); animation: sa-in .35s ease both;
  transition: transform .15s ease, box-shadow .15s ease, border-color .15s ease; }
.sa-kpi:hover { transform: translateY(-1px); box-shadow: var(--sa-shadow-md); border-color: var(--sa-border-strong); }
.sa-kpi-top { display: flex; align-items: center; justify-content: space-between; }
.sa-kpi-label { font-size: .8125rem; color: var(--sa-text-2); font-weight: 500; }
.sa-kpi-icon { width: 30px; height: 30px; border-radius: 8px; display: grid; place-items: center;
  background: var(--sa-accent-soft); color: var(--sa-accent-text); }
.sa-kpi-icon.danger { background: var(--sa-danger-soft); color: var(--sa-danger); }
.sa-kpi-icon.success { background: var(--sa-success-soft); color: var(--sa-success); }
.sa-kpi-icon.warning { background: var(--sa-warning-soft); color: var(--sa-warning); }
.sa-kpi-value { font-size: 1.75rem; font-weight: 680; letter-spacing: -0.03em; color: var(--sa-text);
  margin-top: .45rem; line-height: 1.1; font-variant-numeric: tabular-nums; }
.sa-kpi-hint { font-size: .75rem; color: var(--sa-text-3); margin-top: .3rem; }

/* ---------- badges ---------- */
.sa-badge { display: inline-flex; align-items: center; gap: .3rem; padding: .14rem .5rem;
  border-radius: 6px; font-size: .75rem; font-weight: 560; line-height: 1.35; white-space: nowrap;
  border: 1px solid transparent; }
.sa-badge .sa-ic { font-size: 14px; }
.sa-badge.neutral { background: var(--sa-neutral-soft); color: var(--sa-text-2); border-color: var(--sa-border); }
.sa-badge.accent { background: var(--sa-accent-soft); color: var(--sa-accent-text); }
.sa-badge.success { background: var(--sa-success-soft); color: var(--sa-success); }
.sa-badge.warning { background: var(--sa-warning-soft); color: var(--sa-warning); }
.sa-badge.danger { background: var(--sa-danger-soft); color: var(--sa-danger); }
.sa-dot { width: 6px; height: 6px; border-radius: 50%; background: currentColor; display: inline-block; }
.sa-badges { display: flex; flex-wrap: wrap; gap: .35rem; align-items: center; }

/* ---------- conversation ---------- */
.st-key-page-chat { max-width: 860px; margin: 0 auto; }
[data-testid="stBottomBlockContainer"] { max-width: 860px; padding: 0 2.5rem 1.5rem; }
[data-testid="stBottom"] > div { background: var(--sa-bg) !important; }
.sa-thread { display: flex; flex-direction: column; gap: 1.1rem; margin-top: .5rem; }
.sa-msg { display: flex; gap: .75rem; animation: sa-in .3s ease both; }
.sa-msg-user { justify-content: flex-end; }
.sa-bubble-user { background: var(--sa-user-bubble); color: var(--sa-user-text); padding: .65rem .95rem;
  border-radius: 14px 14px 4px 14px; max-width: 75%; font-size: .9375rem; line-height: 1.5;
  box-shadow: var(--sa-shadow-sm); overflow-wrap: anywhere; }
.sa-bot-avatar { width: 32px; height: 32px; border-radius: 9px; flex-shrink: 0; display: grid;
  place-items: center; color: #fff; background: linear-gradient(135deg, #6e6ef0, #4b4bc8);
  box-shadow: var(--sa-shadow-sm); }
.sa-bot-avatar .sa-ic { font-size: 18px; }
.sa-bot { flex: 1; min-width: 0; }
.sa-bot-name { font-size: .8125rem; font-weight: 600; color: var(--sa-text); margin-bottom: .3rem;
  display: flex; align-items: center; gap: .45rem; }
.sa-bot-name span.sa-muted { font-weight: 400; }
.sa-bot-text { color: var(--sa-text); font-size: .9375rem; line-height: 1.6; overflow-wrap: anywhere; }
.sa-bot-text p { margin: 0 0 .55rem; }
.sa-bot-text p:last-child { margin-bottom: 0; }
.sa-solution { margin: .6rem 0 .7rem; border: 1px solid var(--sa-border); border-radius: 12px;
  background: var(--sa-surface); box-shadow: var(--sa-shadow-sm); overflow: hidden; }
.sa-solution-head { display: flex; align-items: center; gap: .6rem; padding: .7rem 1rem;
  border-bottom: 1px solid var(--sa-border); background: var(--sa-surface-2); }
.sa-solution-head .sa-kb { font-family: var(--sa-mono); font-size: .75rem; color: var(--sa-accent-text);
  background: var(--sa-accent-soft); padding: .1rem .4rem; border-radius: 5px; white-space: nowrap; }
.sa-solution-head .sa-sol-title { font-weight: 600; font-size: .875rem; color: var(--sa-text); }
.sa-steps { list-style: none; margin: 0; padding: .45rem 1rem .6rem; counter-reset: etape; }
.sa-steps li { counter-increment: etape; display: flex; gap: .7rem; padding: .45rem 0;
  font-size: .9rem; color: var(--sa-text); line-height: 1.5; }
.sa-steps li + li { border-top: 1px dashed var(--sa-border); }
.sa-steps li::before { content: counter(etape); flex-shrink: 0; width: 22px; height: 22px;
  border-radius: 50%; display: grid; place-items: center; font-size: .72rem; font-weight: 650;
  color: var(--sa-accent-text); background: var(--sa-accent-soft); margin-top: 1px; }
.sa-callout { display: flex; gap: .55rem; align-items: flex-start; padding: .6rem .8rem; margin: 0 1rem .8rem;
  border-radius: 8px; font-size: .8125rem; line-height: 1.45; background: var(--sa-warning-soft);
  color: var(--sa-warning); }
.sa-callout.danger { background: var(--sa-danger-soft); color: var(--sa-danger); }
.sa-callout.info { background: var(--sa-accent-soft); color: var(--sa-accent-text); }
.sa-callout.success { background: var(--sa-success-soft); color: var(--sa-success); }
.sa-callout .sa-ic { font-size: 17px; margin-top: 1px; }
.sa-meta { display: flex; flex-wrap: wrap; align-items: center; gap: .4rem; margin: .55rem 0 0;
  font-size: .75rem; color: var(--sa-text-3); }
.sa-conf { display: inline-flex; align-items: center; gap: .35rem; }
.sa-conf-bar { width: 48px; height: 5px; border-radius: 4px; background: var(--sa-surface-3); overflow: hidden; }
.sa-conf-bar > i { display: block; height: 100%; background: var(--sa-accent); border-radius: 4px; }
.st-key-actions { padding-left: 2.75rem; }
.st-key-actions [data-testid="stHorizontalBlock"], .st-key-actions > div { gap: .5rem; }

/* accueil du chat */
.sa-hero { text-align: center; padding: 2.5rem 1rem 1.25rem; animation: sa-in .4s ease both; }
.sa-hero-icon { width: 52px; height: 52px; margin: 0 auto .9rem; border-radius: 14px; display: grid;
  place-items: center; color: #fff; background: linear-gradient(135deg, #6e6ef0, #4b4bc8);
  box-shadow: 0 10px 24px -8px rgba(91, 91, 214, .55); }
.sa-hero-icon .sa-ic { font-size: 28px; }
.sa-hero h2 { font-size: 1.45rem; font-weight: 680; margin: 0 0 .35rem; color: var(--sa-text); }
.sa-hero p { color: var(--sa-text-2); margin: 0; font-size: .9375rem; }
.st-key-suggestions [data-testid="stHorizontalBlock"] { gap: .6rem; }
.st-key-suggestions button { width: 100%; min-height: 3.4rem; justify-content: flex-start !important;
  text-align: left; border-radius: 10px !important; }
.st-key-suggestions button p { font-size: .875rem; white-space: normal; text-align: left; }

/* ---------- ticket : brouillon, créé, suivi ---------- */
.sa-ticket-head { display: flex; align-items: center; justify-content: space-between; gap: .75rem;
  flex-wrap: wrap; }
.sa-ticket-id { font-family: var(--sa-mono); font-size: 1.35rem; font-weight: 650; color: var(--sa-text);
  letter-spacing: -0.01em; }
.sa-fields { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: .6rem;
  margin-top: .85rem; }
.sa-field { background: var(--sa-surface-2); border: 1px solid var(--sa-border); border-radius: 10px;
  padding: .6rem .75rem; }
.sa-field-label { font-size: .7rem; font-weight: 600; letter-spacing: .05em; text-transform: uppercase;
  color: var(--sa-text-3); display: flex; align-items: center; gap: .3rem; }
.sa-field-label .sa-ic { font-size: 14px; }
.sa-field-value { font-size: .9375rem; font-weight: 560; color: var(--sa-text); margin-top: .25rem;
  overflow-wrap: anywhere; }
.sa-section-label { font-size: .75rem; font-weight: 600; color: var(--sa-text-3); text-transform: uppercase;
  letter-spacing: .05em; margin: 1rem 0 .45rem; }
.sa-quote { border-left: 3px solid var(--sa-accent); background: var(--sa-surface-2); border-radius: 0 8px 8px 0;
  padding: .6rem .85rem; color: var(--sa-text); font-size: .9rem; line-height: 1.5; overflow-wrap: anywhere; }
.sa-chip { display: inline-flex; font-family: var(--sa-mono); font-size: .75rem; padding: .12rem .45rem;
  border-radius: 6px; background: var(--sa-surface-3); color: var(--sa-text-2); margin: 0 .3rem .3rem 0; }
.sa-success-hero { display: flex; align-items: center; gap: .9rem; }
.sa-success-icon { width: 44px; height: 44px; border-radius: 50%; display: grid; place-items: center;
  background: var(--sa-success-soft); color: var(--sa-success); flex-shrink: 0;
  animation: sa-pop .45s cubic-bezier(.2, .9, .3, 1.3) both; }
.sa-success-icon .sa-ic { font-size: 26px; }
.sa-timeline { display: flex; align-items: center; margin: 1.1rem 0 .3rem; }
.sa-tl-step { display: flex; flex-direction: column; align-items: center; gap: .35rem; flex: 0 0 auto;
  font-size: .75rem; color: var(--sa-text-3); font-weight: 500; }
.sa-tl-dot { width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center;
  border: 2px solid var(--sa-border-strong); background: var(--sa-surface); color: var(--sa-text-3); }
.sa-tl-dot .sa-ic { font-size: 15px; }
.sa-tl-step.done .sa-tl-dot { background: var(--sa-accent); border-color: var(--sa-accent); color: #fff; }
.sa-tl-step.current .sa-tl-dot { border-color: var(--sa-accent); color: var(--sa-accent-text);
  box-shadow: 0 0 0 4px var(--sa-accent-ring); }
.sa-tl-step.done, .sa-tl-step.current { color: var(--sa-text); }
.sa-tl-line { flex: 1; height: 2px; background: var(--sa-border-strong); margin: 0 .4rem 1.3rem; border-radius: 2px; }
.sa-tl-line.done { background: var(--sa-accent); }

/* ---------- tableau ---------- */
.sa-table-wrap { border: 1px solid var(--sa-border); border-radius: 12px; overflow: auto;
  background: var(--sa-surface); box-shadow: var(--sa-shadow-sm); max-height: 620px; }
table.sa-table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: .8125rem; }
.sa-table th { position: sticky; top: 0; z-index: 1; background: var(--sa-surface-2); color: var(--sa-text-3);
  font-weight: 600; text-align: left; padding: .6rem .8rem; font-size: .72rem; text-transform: uppercase;
  letter-spacing: .04em; border-bottom: 1px solid var(--sa-border); white-space: nowrap; }
.sa-table td { padding: .6rem .8rem; border-bottom: 1px solid var(--sa-border); color: var(--sa-text);
  vertical-align: middle; }
.sa-table tr:last-child td { border-bottom: 0; }
.sa-table tbody tr { transition: background-color .12s ease; }
.sa-table tbody tr:hover td { background: var(--sa-surface-2); }
.sa-table td.num { color: var(--sa-text-3); font-variant-numeric: tabular-nums; width: 1%; }
.sa-table td.msg { max-width: 360px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  color: var(--sa-text-2); }
.sa-table td.mono { font-family: var(--sa-mono); font-size: .75rem; color: var(--sa-text-2); }
.sa-table td.mono, .sa-table td.delai, .sa-table td.prio, .sa-table td.cat, .sa-table td.tech,
.sa-table td.id, .sa-table td.priorite, .sa-table td.statut { white-space: nowrap; }
/* résumé : largeur minimale, le tableau défile au lieu d'empiler des lignes très hautes */
.sa-table td.resume { min-width: 260px; }
.sa-table td.prio .sa-badge + .sa-badge { margin-left: .25rem; }
.sa-table tr.critique td:first-child { box-shadow: inset 3px 0 0 var(--sa-danger); }
.sa-pager { display: flex; align-items: center; justify-content: space-between; font-size: .8125rem;
  color: var(--sa-text-3); margin-top: .5rem; }

/* ---------- état vide ---------- */
.sa-empty { text-align: center; padding: 2.25rem 1rem; border: 1.5px dashed var(--sa-border-strong);
  border-radius: 12px; background: var(--sa-surface); color: var(--sa-text-2); }
.sa-empty .sa-ic { font-size: 30px; color: var(--sa-text-3); }
.sa-empty-title { font-weight: 600; color: var(--sa-text); margin: .45rem 0 .2rem; }
.sa-empty-text { font-size: .875rem; }

/* ---------- connexion ---------- */
.st-key-login { max-width: 1060px; margin: 2vh auto 0; }
.sa-login-panel { position: relative; overflow: hidden; border-radius: 16px; padding: 2.25rem 2.25rem 2rem;
  min-height: 520px; color: #eef0ff; display: flex; flex-direction: column;
  background: radial-gradient(120% 90% at 100% 0%, #6b6bea 0%, rgba(107,107,234,0) 55%),
              linear-gradient(160deg, #2b2d8f 0%, #1a1b4b 55%, #121331 100%);
  box-shadow: 0 20px 40px -20px rgba(30, 31, 90, .6); animation: sa-in .4s ease both; }
.sa-login-panel::after { content: ""; position: absolute; inset: 0; pointer-events: none; opacity: .35;
  background-image: linear-gradient(rgba(255,255,255,.06) 1px, transparent 1px),
                    linear-gradient(90deg, rgba(255,255,255,.06) 1px, transparent 1px);
  background-size: 28px 28px; mask-image: linear-gradient(180deg, #000, transparent 85%); }
.sa-login-panel .sa-brand-name { color: #fff; }
.sa-login-panel .sa-brand-sub { color: #c7c9ff; }
.sa-login-panel h1 { color: #fff !important; font-size: 1.9rem; line-height: 1.2; font-weight: 700;
  margin: 2.2rem 0 .7rem; letter-spacing: -0.03em; }
.sa-login-panel p { color: #d4d6ff; font-size: .95rem; line-height: 1.55; margin: 0; }
.sa-login-panel .sa-feature { display: flex; gap: .75rem; align-items: flex-start; margin-top: 1.1rem; position: relative; z-index: 1; }
.sa-login-panel .sa-feature .sa-ic { width: 32px; height: 32px; border-radius: 8px; display: grid; place-items: center;
  background: rgba(255,255,255,.1); color: #fff; font-size: 18px; flex-shrink: 0; }
.sa-login-panel .sa-feature b { color: #fff; font-weight: 600; font-size: .9rem; display: block; }
.sa-login-panel .sa-feature span.sa-ft { color: #c4c6f5; font-size: .8125rem; }
.sa-login-panel .sa-login-stats { display: flex; gap: 1.5rem; margin-top: auto; padding-top: 1.75rem; position: relative; z-index: 1; }
.sa-login-panel .sa-login-stats div b { display: block; font-size: 1.3rem; color: #fff; font-weight: 700; }
.sa-login-panel .sa-login-stats div span { font-size: .75rem; color: #b9bcf2; }
.st-key-card-login { padding: 2rem 2rem 1.6rem !important; margin-top: 1.5rem; }
.st-key-card-login [data-testid="stForm"] { border: 0; padding: 0; }
.sa-login-title { font-size: 1.4rem; font-weight: 680; color: var(--sa-text); letter-spacing: -0.02em; }
.sa-login-sub { color: var(--sa-text-2); font-size: .9rem; margin: .3rem 0 1.1rem; }
.sa-login-foot { font-size: .8125rem; color: var(--sa-text-3); text-align: center; margin-top: .9rem; }

/* ---------- widgets natifs ---------- */
[data-testid="stWidgetLabel"] p, [data-testid="stWidgetLabel"] label { color: var(--sa-text-2) !important;
  font-size: .8125rem !important; font-weight: 550 !important; }
[data-testid="stTextInputRootElement"], [data-testid="stTextAreaRootElement"] {
  background: var(--sa-surface) !important; border: 1px solid var(--sa-border-strong) !important;
  border-radius: 8px !important; box-shadow: var(--sa-shadow-sm);
  transition: border-color .15s ease, box-shadow .15s ease; }
[data-testid="stTextInputRootElement"]:hover { border-color: var(--sa-text-3) !important; }
[data-testid="stTextInputRootElement"]:focus-within, [data-testid="stTextAreaRootElement"]:focus-within {
  border-color: var(--sa-accent) !important; box-shadow: 0 0 0 3px var(--sa-accent-ring) !important; }
.stApp input, .stApp textarea { background: transparent !important; color: var(--sa-text) !important;
  -webkit-text-fill-color: var(--sa-text) !important; caret-color: var(--sa-accent); }
.stApp input::placeholder, .stApp textarea::placeholder { color: var(--sa-text-3) !important;
  -webkit-text-fill-color: var(--sa-text-3) !important; opacity: 1; }
[data-testid="stTextInputRootElement"] button { color: var(--sa-text-3) !important; background: transparent !important; }
[data-testid="stForm"] { border: 0; padding: 0; background: transparent; }

.stApp button[data-testid^="stBaseButton"] { border-radius: 8px; font-weight: 550; min-height: 2.35rem;
  transition: background-color .15s ease, border-color .15s ease, color .15s ease, box-shadow .15s ease,
  transform .05s ease; }
.stApp button[data-testid^="stBaseButton"]:active { transform: translateY(1px); }
.stApp button[data-testid="stBaseButton-secondary"],
.stApp button[data-testid="stBaseButton-secondaryFormSubmit"] {
  background: var(--sa-surface); color: var(--sa-text); border: 1px solid var(--sa-border-strong);
  box-shadow: var(--sa-shadow-sm); }
.stApp button[data-testid="stBaseButton-secondary"]:hover,
.stApp button[data-testid="stBaseButton-secondaryFormSubmit"]:hover {
  background: var(--sa-surface-2); border-color: var(--sa-text-3); color: var(--sa-text); }
.stApp button[data-testid="stBaseButton-primary"],
.stApp button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--sa-accent); border: 1px solid var(--sa-accent); color: #fff;
  box-shadow: 0 1px 2px rgba(16, 24, 40, .1), inset 0 1px 0 rgba(255,255,255,.12); }
.stApp button[data-testid="stBaseButton-primary"]:hover,
.stApp button[data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: var(--sa-accent-hover); border-color: var(--sa-accent-hover); color: #fff; }
.stApp button[data-testid="stBaseButton-tertiary"] { color: var(--sa-text-2); }
.stApp button[data-testid="stBaseButton-tertiary"]:hover { color: var(--sa-text); }
.stApp button[data-testid^="stBaseButton"]:focus-visible { outline: none;
  box-shadow: 0 0 0 3px var(--sa-accent-ring) !important; }
.stApp button[data-testid^="stBaseButton"] p { font-weight: 550; }
.stApp button[data-variant="pills"] { background: var(--sa-surface) !important; color: var(--sa-text-2) !important;
  border: 1px solid var(--sa-border-strong) !important; border-radius: 999px !important;
  transition: background-color .15s ease, border-color .15s ease, color .15s ease; }
.stApp button[data-variant="pills"]:hover { color: var(--sa-text) !important; border-color: var(--sa-text-3) !important; }
.stApp button[data-variant="pills"][aria-pressed="true"] { background: var(--sa-accent-soft) !important;
  color: var(--sa-accent-text) !important; border-color: var(--sa-accent) !important; }
.stApp button[data-variant="pills"] * { color: inherit !important; }
/* boutons segmentés (« View » de la file des tickets) : suivent le thème */
.stApp button[data-variant="segmented_control"] { background: var(--sa-surface) !important;
  color: var(--sa-text-2) !important; border-color: var(--sa-border-strong) !important; }
.stApp button[data-variant="segmented_control"]:hover { color: var(--sa-text) !important;
  background: var(--sa-surface-2) !important; }
.stApp button[data-variant="segmented_control"][aria-checked="true"] {
  background: var(--sa-accent-soft) !important; color: var(--sa-accent-text) !important;
  border-color: var(--sa-accent) !important; }
.stApp button[data-variant="segmented_control"] * { color: inherit !important; }
/* listes déroulantes (st.selectbox) : champ et menu ouvert, au thème clair comme au sombre */
[data-testid="stSelectbox"] [role="group"] { background: var(--sa-surface) !important;
  border: 1px solid var(--sa-border-strong) !important; border-radius: 8px !important;
  box-shadow: var(--sa-shadow-sm); }
[data-testid="stSelectbox"] [role="group"]:focus-within { border-color: var(--sa-accent) !important;
  box-shadow: 0 0 0 3px var(--sa-accent-ring) !important; }
[data-testid="stSelectbox"] button, [data-testid="stSelectbox"] svg { color: var(--sa-text-3) !important;
  background: transparent !important; }
[data-testid="stSelectboxVirtualDropdown"] { background: var(--sa-surface) !important;
  border: 1px solid var(--sa-border-strong) !important; border-radius: 10px !important;
  box-shadow: var(--sa-shadow-md) !important; }
[data-testid="stSelectboxVirtualDropdown"] [role="option"] { color: var(--sa-text) !important;
  background: transparent !important; }
[data-testid="stSelectboxVirtualDropdown"] [role="option"]:hover,
[data-testid="stSelectboxVirtualDropdown"] [role="option"][data-focused="true"] {
  background: var(--sa-surface-3) !important; }
[data-testid="stSelectboxVirtualDropdown"] [role="option"][aria-selected="true"] {
  background: var(--sa-accent-soft) !important; color: var(--sa-accent-text) !important; }
[data-testid="stSelectboxVirtualDropdown"] [role="option"] * { color: inherit !important; }
[data-testid="stCheckbox"] label > div:first-of-type { background: var(--sa-border-strong) !important; }
[data-testid="stCheckbox"] label:has(input:checked) > div:first-of-type { background: var(--sa-accent) !important; }
[data-testid="stCheckbox"] label > div:first-of-type > div { background: #ffffff !important;
  box-shadow: 0 1px 2px rgba(0, 0, 0, .25); }

[data-testid="stChatInput"] { background: var(--sa-surface) !important; border: 1px solid var(--sa-border-strong) !important;
  border-radius: 14px !important; box-shadow: var(--sa-shadow-md); }
[data-testid="stChatInput"]:focus-within { border-color: var(--sa-accent) !important;
  box-shadow: 0 0 0 3px var(--sa-accent-ring), var(--sa-shadow-md) !important; }
[data-testid="stChatInput"] > div, [data-testid="stChatInput"] [data-baseweb="textarea"],
[data-testid="stChatInput"] [data-baseweb="base-input"] { background: transparent !important; border: 0 !important; }
[data-testid="stChatInputSubmitButton"] { background: var(--sa-accent) !important; color: #fff !important;
  border-radius: 9px !important; }
[data-testid="stChatInputSubmitButton"]:disabled { background: var(--sa-surface-3) !important;
  color: var(--sa-text-3) !important; }

[data-testid="stFileUploaderDropzone"] { background: var(--sa-surface) !important; border: 1.5px dashed var(--sa-border-strong) !important;
  border-radius: 12px !important; padding: 1.2rem !important; transition: border-color .15s ease, background-color .15s ease; }
[data-testid="stFileUploaderDropzone"]:hover { border-color: var(--sa-accent) !important; background: var(--sa-accent-soft) !important; }
[data-testid="stFileUploaderDropzoneInstructions"] *,
[data-testid="stFileUploader"] small { color: var(--sa-text-2) !important; }
[data-testid="stFileChip"] { background: var(--sa-surface-2) !important; border: 1px solid var(--sa-border);
  border-radius: 8px; }
[data-testid="stFileChip"] * { color: var(--sa-text-2) !important; }
[data-testid="stFileUploaderDropzone"] svg { color: var(--sa-accent-text) !important; }

[data-testid="stExpander"] details { background: var(--sa-surface); border: 1px solid var(--sa-border) !important;
  border-radius: 12px !important; box-shadow: var(--sa-shadow-sm); }
[data-testid="stExpander"] summary { color: var(--sa-text) !important; font-weight: 550; }
[data-testid="stExpander"] summary:hover { color: var(--sa-accent-text) !important; }
[data-testid="stExpander"] svg { color: var(--sa-text-3) !important; }

[data-testid="stAlertContainer"] { border-radius: 10px !important; border: 1px solid var(--sa-border); }
/* fond des messages : celui du thème (sinon fond clair de Streamlit en mode sombre) */
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) { background: var(--sa-accent-soft) !important; }
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) { background: var(--sa-danger-soft) !important; }
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) { background: var(--sa-success-soft) !important; }
[data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) { background: var(--sa-warning-soft) !important; }
[data-testid="stAlertContentError"], [data-testid="stAlertContentError"] * { color: var(--sa-danger) !important; }
[data-testid="stAlertContentSuccess"], [data-testid="stAlertContentSuccess"] * { color: var(--sa-success) !important; }
[data-testid="stAlertContentInfo"], [data-testid="stAlertContentInfo"] * { color: var(--sa-accent-text) !important; }
[data-testid="stAlertContentWarning"], [data-testid="stAlertContentWarning"] * { color: var(--sa-warning) !important; }

[data-testid="stCheckbox"] label p, [data-testid="stToggle"] label p, .stCheckbox p { color: var(--sa-text-2) !important; }
[data-testid="stSpinner"], [data-testid="stSpinner"] * { color: var(--sa-text-2) !important; }
[data-testid="stVegaLiteChart"], .vega-embed, .vega-embed summary { background: transparent !important; }
[data-testid="stTooltipIcon"] svg { color: var(--sa-text-3) !important; }
[data-testid="stElementToolbar"] { display: none; }
hr { border-color: var(--sa-border) !important; }

/* ---------- animations ---------- */
@keyframes sa-in { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
@keyframes sa-pop { from { opacity: 0; transform: scale(.6); } to { opacity: 1; transform: scale(1); } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }

/* ---------- petits écrans ---------- */
@media (max-width: 900px) {
  [data-testid="stMainBlockContainer"] { padding: 1.5rem 1rem 3rem; }
  .sa-grid-3, .sa-grid-4 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .sa-login-panel { min-height: 0; }
  .sa-login-panel .sa-login-stats { flex-wrap: wrap; }
  [data-testid="stBottomBlockContainer"] { padding: 0 1rem 1rem; }
  .st-key-actions { padding-left: 0; }
}
@media (max-width: 560px) {
  .sa-grid-2, .sa-grid-3, .sa-grid-4 { grid-template-columns: 1fr; }
  .sa-title { font-size: 1.35rem; }
  .sa-bubble-user { max-width: 90%; }
  .sa-timeline { flex-wrap: wrap; row-gap: .6rem; }
}
"""


def appliquer() -> Theme:
    """Injecte les tokens du thème courant et la feuille de style ; écrit le cookie si besoin."""
    theme = theme_courant()
    st.html(f"<style>{variables(theme)}{CSS}</style>")
    if st.session_state.pop("ecrire_cookie", False):
        st.html(f"<script>document.cookie='{COOKIE}={theme}; path=/; max-age=31536000; "
                "SameSite=Lax';</script>", unsafe_allow_javascript=True)
    return theme
