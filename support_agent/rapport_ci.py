"""Résultats du modèle en Markdown, pour l'onglet « Summary » d'un run de la CI.

    python -m support_agent.rapport_ci                # tableau Markdown
    python -m support_agent.rapport_ci --verifier     # + code 1 si un objectif tenu régresse

Lit les fichiers écrits par les commandes du projet :
data/processed/resume.json (construire), models/metrics.json (train),
models/eval_validation.json (evaluer validation), models/bilan_tickets.json (bilan_tickets).
Le jeu indépendant n'est jamais lu ici : il reste réservé à la mesure finale (T12).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from support_agent.config import MODELS, PROCESSED


@dataclass(frozen=True)
class Objectif:
    nom: str
    valeur: float
    seuil: float
    plus_grand: bool = True  # True : valeur >= seuil ; False : valeur <= seuil
    bloquant: bool = True  # False : affiché, mais n'échoue pas (objectif pas encore atteint)

    @property
    def atteint(self) -> bool:
        return self.valeur >= self.seuil if self.plus_grand else self.valeur <= self.seuil

    def ligne(self, valeur: str, cible: str) -> str:
        etat = "✅" if self.atteint else ("❌" if self.bloquant else "⚠️ pas encore atteint")
        return f"| {self.nom} | **{valeur}** | {cible} | {etat} |"


def _lire(chemin: Path) -> dict[str, Any] | None:
    if not chemin.exists():
        return None
    donnees: dict[str, Any] = json.loads(chemin.read_text(encoding="utf-8"))
    return donnees


def objectifs(ev: dict[str, Any], bilan: dict[str, Any] | None) -> list[tuple[Objectif, str, str]]:
    """Objectifs de la fiche (rubrique 6) mesurés sur la validation et les 30 conversations."""
    c, h = ev["critiques"], ev["hors_sujet"]
    o: list[tuple[Objectif, str, str]] = [
        (Objectif("F1 macro", ev["f1_macro"], 0.85), f"{ev['f1_macro']:.3f}", "≥ 0,85"),
        (Objectif("Bon article en top-1", ev["top1"], 0.75), f"{ev['top1']:.1%}", "≥ 75 %"),
        (Objectif("Bon article en top-3", ev["top3"], 0.90), f"{ev['top3']:.1%}", "≥ 90 %"),
        (Objectif("Cas critiques manqués", c["manques"], 1, plus_grand=False),
         f"{c['manques']} / {c['total']}", "≤ 1"),
        (Objectif("Hors sujet refusés", h["taux_refus"] or 0.0, 0.90, bloquant=False),
         f"{h['refuses']} / {h['total']}", "≥ 90 %"),
    ]
    if bilan is not None:
        bons = (bilan["tickets_corrects"] == bilan["tickets_attendus"]
                and not bilan["tickets_en_trop"])
        o.append((Objectif("30 conversations : tickets attendus, aucun en trop", float(bons), 1),
                  f"{bilan['tickets_crees']} créés · {bilan['tickets_corrects']} corrects · "
                  f"{bilan['tickets_en_trop']} en trop", f"{bilan['tickets_attendus']} attendus"))
    return o


def rapport(models: Path = MODELS, processed: Path = PROCESSED) -> tuple[str, bool]:
    """(Markdown, vrai si tous les objectifs bloquants sont tenus)."""
    donnees = _lire(processed / "resume.json")
    metrics = _lire(models / "metrics.json")
    ev = _lire(models / "eval_validation.json")
    bilan = _lire(models / "bilan_tickets.json")
    lignes = ["## Résultats du modèle (run de la CI)", ""]
    ok = True

    if donnees:
        lignes += ["### Données d'entraînement", "",
                   f"**{donnees['lignes_finales']} lignes** après doublons et anti-fuite "
                   f"({donnees['retires_anti_fuite']} retirées car trop proches d'un texte "
                   "d'évaluation).", "", "| Source | Lignes | Mots par message |",
                   "| --- | --- | --- |"]
        mots = donnees.get("mots_moyens_par_source", {})
        lignes += [f"| {s} | {n} | {mots.get(s, '—')} |" for s, n in donnees["par_source"].items()]
        lignes.append("")
    if metrics and "test_20pct" in metrics:
        t = metrics["test_20pct"]
        lignes += ["### Entraînement : test sur 20 % tenus à part", "",
                   f"F1 macro **{t['f1_macro']}** · exactitude {t['exactitude']} · "
                   f"abstention {t['abstention']:.1%} · {metrics['lignes']} lignes · "
                   f"{metrics.get('duree_s', '—')} s", ""]
    if ev:
        lignes += ["### Objectifs de la fiche, mesurés sur `jeu_validation.csv` "
                   f"({ev['lignes']} messages)", "", "| Mesure | Valeur | Objectif | État |",
                   "| --- | --- | --- | --- |"]
        for objectif, valeur, cible in objectifs(ev, bilan):
            lignes.append(objectif.ligne(valeur, cible))
            ok = ok and (objectif.atteint or not objectif.bloquant)
        lignes += ["", f"Abstention {ev['abstention']:.1%} · exactitude des réponses données "
                       f"{ev['exactitude_reponses_donnees']} · {ev['temps_moyen_ms']} ms par "
                       "message", "", "| Classe | F1 |", "| --- | --- |"]
        lignes += [f"| `{k}` | {v['f1']} |" for k, v in ev["par_classe"].items()]
        lignes.append("")
    else:
        lignes += ["⚠️ `models/eval_validation.json` absent : lancer "
                   "`python -m support_agent.evaluer validation`.", ""]
        ok = False
    return "\n".join(lignes), ok


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--verifier", action="store_true",
                   help="code de sortie 1 si un objectif tenu régresse")
    args = p.parse_args(argv)
    texte, ok = rapport()
    print(texte)
    if args.verifier and not ok:
        print("Un objectif de la fiche n'est plus tenu.", file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":  # pragma: no cover
    main()
