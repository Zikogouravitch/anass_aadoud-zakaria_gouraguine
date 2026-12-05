"""Suivi MLflow et registre des modèles (T20).

    python -m support_agent.registre enregistrer        # étape « registre » du pipeline DVC
    python -m support_agent.registre promouvoir --version 3 --raison "..."
    python -m support_agent.registre champion            # le modèle champion actuel
    mlflow ui --backend-store-uri sqlite:///mlflow.db   # interface : runs, métriques, versions

`enregistrer` fait, après chaque `dvc repro` ou `dvc exp run` :
1. un **run** MLflow (expérience « agent-support-info ») : paramètres de params.yaml,
   métriques (test 20 %, validation, bilan des conversations), fichiers de mesure, dvc.lock,
   et le modèle lui-même au format MLflow (pyfunc) ;
2. une **version** du modèle « agent-support-info » dans le registre, avec ses étiquettes :
   empreinte des prédictions, commit Git, empreintes DVC des données et du modèle ;
3. la **vérification des seuils** (F1 ≥ 0,85, top-1 ≥ 0,75, top-3 ≥ 0,90, ≤ 1 cas critique
   manqué, 10 tickets corrects sans ticket en trop) : en dessous, la commande échoue, donc
   `dvc repro` et la CI échouent (validation automatique du pipeline) ;
4. la **comparaison avec le champion** (alias `champion`) : même empreinte de prédictions →
   « identique au champion » ; meilleur d'au moins 0,01 de F1 → alias `challenger`, à promouvoir
   à la main. Le 1er modèle qui passe les seuils devient champion.

`promouvoir` déplace l'alias `champion` (l'ancien prend l'alias `precedent`) et écrit
`models/champion.json`, versionné dans Git : c'est la trace portable du champion, même sans la
base MLflow (fichier local `mlflow.db`, ignoré par Git). Une version n'est promue que si ses
paramètres sont ceux de params.yaml : l'application sert toujours le modèle du pipeline.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import warnings
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from mlflow.pyfunc import PythonModel

from support_agent.config import MODELS, PAQUET, RACINE

NOM_MODELE = "agent-support-info"
EXPERIENCE = "agent-support-info"
ALIAS_CHAMPION, ALIAS_CHALLENGER, ALIAS_PRECEDENT = "champion", "challenger", "precedent"
MARGE_F1 = 0.01  # amélioration minimale du F1 de validation pour proposer un nouveau champion
SEUILS_MIN = {"f1_macro": 0.85, "top1": 0.75, "top3": 0.90}
SEUILS_MAX = {"critiques_manques": 1, "tickets_en_trop": 0, "tickets_manques": 0}
CHAMPION = MODELS / "champion.json"
REGISTRE = MODELS / "registre.json"
# MLflow conseille des annotations sur predict ; la signature est donnée explicitement
warnings.filterwarnings("ignore", message=r".*Add type hints to the `predict` method.*")


def uri_suivi() -> str:
    """Base MLflow : MLFLOW_TRACKING_URI (ex. DagsHub) ou le fichier local mlflow.db."""
    return os.environ.get("MLFLOW_TRACKING_URI") or f"sqlite:///{(RACINE / 'mlflow.db').as_posix()}"


def _json(chemin: Path) -> dict[str, Any]:
    donnees: dict[str, Any] = json.loads(chemin.read_text(encoding="utf-8"))
    return donnees


def _ecrire(chemin: Path, donnees: dict[str, Any]) -> None:
    chemin.write_text(json.dumps(donnees, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8", newline="\n")


def resultats(dossier: Path = MODELS) -> dict[str, Any]:
    """Les mesures produites par le pipeline (entraînement, validation, bilan)."""
    return {"entrainement": _json(dossier / "metrics.json"),
            "validation": _json(dossier / "eval_validation.json"),
            "bilan": _json(dossier / "bilan_tickets.json")}


def indicateurs(r: dict[str, Any]) -> dict[str, float]:
    """Métriques à plat, telles qu'enregistrées dans MLflow."""
    v, b, e = r["validation"], r["bilan"], r["entrainement"]
    test = e.get("test_20pct", {})
    sortie = {
        "f1_macro": v["f1_macro"], "top1": v["top1"], "top3": v["top3"],
        "abstention": v["abstention"],
        "exactitude_reponses_donnees": v["exactitude_reponses_donnees"],
        "critiques_manques": v["critiques"]["manques"],
        "hors_sujet_refuses": v["hors_sujet"]["refuses"],
        "tickets_corrects": b["tickets_corrects"], "tickets_en_trop": b["tickets_en_trop"],
        "tickets_manques": b["tickets_manques"],
        "conversations_conformes": b["conversations_conformes"],
        "test20_f1_macro": test.get("f1_macro"), "test20_exactitude": test.get("exactitude"),
        "duree_entrainement_s": e.get("duree_s"),
    }
    return {k: float(x) for k, x in sortie.items() if x is not None}


def echecs_seuils(m: dict[str, float]) -> list[str]:
    """Les seuils non respectés (liste vide : le modèle peut être promu)."""
    raisons = [f"{k} = {m[k]} < {s}" for k, s in SEUILS_MIN.items() if m[k] < s]
    raisons += [f"{k} = {m[k]:g} > {s}" for k, s in SEUILS_MAX.items() if m[k] > s]
    return raisons


def params_a_plat(fichier: Path = RACINE / "params.yaml") -> dict[str, Any]:
    if not fichier.is_file():
        return {}
    donnees = yaml.safe_load(fichier.read_text(encoding="utf-8")) or {}
    return {f"{section}.{cle}": valeur for section, valeurs in donnees.items()
            for cle, valeur in (valeurs or {}).items()}


def _commit_git() -> str:
    try:
        r = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=RACINE,
                           capture_output=True, text=True, timeout=10)
    except OSError:  # pragma: no cover - git absent
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def empreintes_dvc(verrou: Path = RACINE / "dvc.lock") -> dict[str, str]:
    """Empreintes DVC des données d'entraînement et du modèle (reproduire : git checkout,
    dvc pull, puis ces empreintes doivent être identiques)."""
    if not verrou.is_file():
        return {}
    etapes = (yaml.safe_load(verrou.read_text(encoding="utf-8")) or {}).get("stages", {})
    sortie: dict[str, str] = {}
    for etape, cle, chemin in (("donnees", "dvc_donnees", "data/processed/entrainement.csv"),
                               ("entrainement", "dvc_modele", "models/support.joblib")):
        for o in etapes.get(etape, {}).get("outs", []):
            if o.get("path") == chemin:
                sortie[cle] = str(o.get("md5", ""))
    return sortie


class ModeleMLflow(PythonModel):  # type: ignore[misc]
    """Le modèle au format MLflow (pyfunc) : `mlflow.pyfunc.load_model(...).predict(df)` sur
    un tableau à colonne `text` renvoie catégorie, confiance, priorité, cas critique, article."""

    modele: Any = None

    def load_context(self, context: Any) -> None:
        import joblib

        self.modele = joblib.load(context.artifacts["modele"])

    def predict(self, context, model_input, params=None):  # type: ignore[no-untyped-def]
        # (pas d'annotations : MLflow en déduirait une signature ; elle est donnée
        # explicitement par SIGNATURE)
        import pandas as pd

        lignes = []
        for texte in model_input["text"].astype(str):
            p = self.modele.predire(texte)
            lignes.append({"categorie": p.categorie, "confiance": p.confiance,
                           "priorite": p.priorite, "critique": p.critique,
                           "article": p.articles[0]["id"] if p.articles else ""})
        return pd.DataFrame(lignes)


def signature() -> Any:
    """Entrée : une colonne de texte ; sortie : la réponse du modèle pour chaque texte."""
    from mlflow.models import ModelSignature
    from mlflow.types import ColSpec, Schema

    return ModelSignature(
        inputs=Schema([ColSpec("string", "text")]),
        outputs=Schema([ColSpec("string", "categorie"), ColSpec("double", "confiance"),
                        ColSpec("string", "priorite"), ColSpec("boolean", "critique"),
                        ColSpec("string", "article")]))


def _client(uri: str | None = None) -> Any:
    import mlflow
    from mlflow import MlflowClient

    uri = uri or uri_suivi()
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    return MlflowClient(tracking_uri=uri, registry_uri=uri)


def _experience(client: Any) -> str:
    exp = client.get_experiment_by_name(EXPERIENCE)
    if exp is not None:
        return str(exp.experiment_id)
    lieu = (RACINE / "mlartifacts").resolve().as_uri() if "MLFLOW_TRACKING_URI" not in os.environ \
        else None
    return str(client.create_experiment(EXPERIENCE, artifact_location=lieu))


def version_alias(client: Any, alias: str) -> Any | None:
    try:
        return client.get_model_version_by_alias(NOM_MODELE, alias)
    except Exception:
        return None


def lire_champion(fichier: Path = CHAMPION) -> dict[str, Any] | None:
    return _json(fichier) if fichier.is_file() else None


def comparer(m: dict[str, float], empreinte: str, champion: Any | None,
             echecs: list[str], reference: dict[str, Any] | None = None) -> tuple[str, str]:
    """(décision, explication) pour une nouvelle version face au champion.

    Sans champion dans la base MLflow (base neuve : autre PC, CI), la référence est
    models/champion.json : la version devient champion seulement si elle a les mêmes
    prédictions ; sans champion.json, le 1er modèle qui respecte les seuils l'est."""
    if echecs:
        return "rejete", "seuils non respectés : " + " ; ".join(echecs)
    if champion is None and reference is not None:
        if reference.get("empreinte_predictions") == empreinte:
            return "champion", (f"mêmes prédictions que le champion de champion.json "
                                f"(version {reference.get('version')}) : modèle reproduit")
        return "challenger", (f"prédictions différentes du champion de champion.json "
                              f"({reference.get('empreinte_predictions')})")
    if champion is None:
        return "champion", "premier modèle qui respecte les seuils"
    if champion.tags.get("empreinte_predictions") == empreinte:
        return "identique", f"mêmes prédictions que le champion (version {champion.version})"
    f1_champion = float(champion.tags.get("f1_macro", "0"))
    if m["f1_macro"] >= f1_champion + MARGE_F1:
        return "challenger", (f"F1 {m['f1_macro']} contre {f1_champion} pour le champion "
                              f"(version {champion.version}) : à promouvoir à la main")
    return "moins_bon", f"F1 {m['f1_macro']} contre {f1_champion} pour le champion"


def enregistrer(dossier: Path = MODELS, uri: str | None = None,
                fichier_modele: Path | None = None) -> dict[str, Any]:
    """Run MLflow + version du registre + décision ; écrit models/registre.json."""
    import mlflow

    client = _client(uri)
    r = resultats(dossier)
    m = indicateurs(r)
    empreinte = r["validation"].get("empreinte_predictions", "")
    params = params_a_plat() or {f"modele.{k}": v for k, v in r["entrainement"]["hyper"].items()}
    echecs = echecs_seuils(m)
    etiquettes = {"empreinte_predictions": empreinte, "commit_git": _commit_git(),
                  "seuils_respectes": "non" if echecs else "oui", **empreintes_dvc()}
    modele = fichier_modele or dossier / "support.joblib"
    with mlflow.start_run(experiment_id=_experience(client),
                          run_name=f"pipeline {datetime.now(UTC):%Y-%m-%d %H:%M}") as run:
        mlflow.log_params({**params, "lignes": r["entrainement"]["lignes"],
                           "version_code": r["entrainement"].get("version", "")})
        mlflow.log_metrics(m)
        mlflow.set_tags(etiquettes)
        for nom in ("metrics.json", "eval_validation.json", "bilan_tickets.json"):
            mlflow.log_artifact(str(dossier / nom), artifact_path="mesures")
        for chemin in (RACINE / "params.yaml", RACINE / "dvc.lock"):
            if chemin.is_file():
                mlflow.log_artifact(str(chemin), artifact_path="pipeline")
        info = mlflow.pyfunc.log_model(
            name="modele", python_model=ModeleMLflow(), artifacts={"modele": str(modele)},
            code_paths=[str(PAQUET)], registered_model_name=NOM_MODELE, signature=signature(),
            pip_requirements=["scikit-learn", "sentence-transformers", "pandas", "joblib",
                              "pydantic-settings", "pyyaml"])
    version = str(info.registered_model_version)
    for cle, valeur in {**etiquettes, "f1_macro": str(m["f1_macro"]),
                        **{f"param.{k}": str(v) for k, v in params.items()}}.items():
        client.set_model_version_tag(NOM_MODELE, version, cle, valeur)
    champion = version_alias(client, ALIAS_CHAMPION)
    reference = lire_champion(dossier / "champion.json")
    decision, explication = comparer(m, empreinte, champion, echecs, reference)
    if decision == "champion":
        client.set_registered_model_alias(NOM_MODELE, ALIAS_CHAMPION, version)
        champion = client.get_model_version(NOM_MODELE, version)
        if reference is None:  # champion.json n'est écrit que s'il n'existe pas (ou promotion)
            _ecrire_champion(champion, m, explication, dossier / "champion.json")
    elif decision == "challenger":
        client.set_registered_model_alias(NOM_MODELE, ALIAS_CHALLENGER, version)
    client.set_model_version_tag(NOM_MODELE, version, "decision", decision)
    bilan = {"version": version, "run_id": run.info.run_id, "decision": decision,
             "explication": explication, "seuils_respectes": not echecs, "indicateurs": m,
             "empreinte_predictions": empreinte,
             "champion": str(champion.version) if champion is not None else None}
    _ecrire(dossier / "registre.json", bilan)
    return bilan


def rapport(dossier: Path = MODELS) -> str:
    """Résumé Markdown pour l'onglet Summary de la CI : décision, seuils, reproduction."""
    b = _json(dossier / "registre.json")
    ref = lire_champion(dossier / "champion.json") or {}
    m = b["indicateurs"]
    reproduit = ref.get("empreinte_predictions") == b["empreinte_predictions"]
    lignes = [
        "## Registre MLflow",
        "",
        "| | |",
        "| --- | --- |",
        f"| Décision | **{b['decision']}** : {b['explication']} |",
        f"| Seuils (F1 ≥ 0,85 · top-1 ≥ 0,75 · top-3 ≥ 0,90 · critiques ≤ 1 · tickets) | "
        f"{'respectés' if b['seuils_respectes'] else '**non respectés**'} |",
        f"| F1 validation · top-1 · top-3 | {m['f1_macro']} · {m['top1']} · {m['top3']} |",
        f"| Empreinte des prédictions | `{b['empreinte_predictions']}` |",
        f"| Champion (`models/champion.json`) | version {ref.get('version', '—')} · "
        f"`{ref.get('empreinte_predictions', '—')}` |",
        f"| Modèle reproduit à l'identique | {'oui' if reproduit else 'non'} |",
    ]
    return "\n".join(lignes) + "\n"


def _ecrire_champion(version: Any, m: dict[str, float] | None, raison: str,
                     fichier: Path = CHAMPION) -> dict[str, Any]:
    tags = dict(version.tags)
    donnees = {
        "modele": NOM_MODELE, "version": str(version.version), "run_id": version.run_id,
        "promu_le": datetime.now(UTC).isoformat(timespec="seconds"), "raison": raison,
        "empreinte_predictions": tags.get("empreinte_predictions", ""),
        "commit_git": tags.get("commit_git", ""),
        "dvc_donnees": tags.get("dvc_donnees", ""), "dvc_modele": tags.get("dvc_modele", ""),
        "params": {k.removeprefix("param."): v for k, v in sorted(tags.items())
                   if k.startswith("param.")},
        "f1_macro_validation": float(tags.get("f1_macro", m["f1_macro"] if m else 0)),
    }
    _ecrire(fichier, donnees)
    return donnees


def promouvoir(version: str, raison: str, uri: str | None = None,
               fichier: Path = CHAMPION) -> dict[str, Any]:
    """Fait d'une version le champion, si elle respecte les seuils et correspond au pipeline."""
    client = _client(uri)
    cible = client.get_model_version(NOM_MODELE, version)
    if cible.tags.get("seuils_respectes") != "oui":
        raise SystemExit(f"Refusé : la version {version} ne respecte pas les seuils")
    attendus = {k: str(v) for k, v in params_a_plat().items()}
    siens = {k.removeprefix("param."): v for k, v in cible.tags.items() if k.startswith("param.")}
    differents = {k: (siens.get(k), v) for k, v in attendus.items() if siens.get(k) != v}
    if differents:
        raise SystemExit(f"Refusé : paramètres de la version {version} différents de "
                         f"params.yaml {differents} ; appliquer l'expérience (dvc exp apply), "
                         "relancer dvc repro, puis promouvoir la nouvelle version")
    ancien = version_alias(client, ALIAS_CHAMPION)
    if ancien is not None and str(ancien.version) != version:
        client.set_registered_model_alias(NOM_MODELE, ALIAS_PRECEDENT, ancien.version)
    client.set_registered_model_alias(NOM_MODELE, ALIAS_CHAMPION, version)
    client.set_model_version_tag(NOM_MODELE, version, "decision", "champion")
    return _ecrire_champion(client.get_model_version(NOM_MODELE, version), None, raison, fichier)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m support_agent.registre", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sous = p.add_subparsers(dest="commande", required=True)
    sous.add_parser("enregistrer", help="run MLflow + version du registre (pipeline DVC)")
    pr = sous.add_parser("promouvoir", help="faire d'une version le champion")
    pr.add_argument("--version", required=True)
    pr.add_argument("--raison", required=True)
    sous.add_parser("champion", help="afficher le champion (models/champion.json)")
    sous.add_parser("rapport", help="résumé Markdown (onglet Summary de la CI)")
    args = p.parse_args(argv)
    if args.commande == "enregistrer":
        b = enregistrer()
        print(f"Version {b['version']} · {b['decision']} : {b['explication']}")
        print(f"Champion : version {b['champion']} · run {b['run_id']} · {uri_suivi()}")
        if not b["seuils_respectes"]:
            raise SystemExit("Pipeline refusé : le modèle ne respecte pas les seuils")
    elif args.commande == "promouvoir":
        c = promouvoir(args.version, args.raison)
        print(f"Champion : version {c['version']} (prédictions {c['empreinte_predictions']})")
    elif args.commande == "rapport":
        print(rapport(), end="")
    else:
        print(CHAMPION.read_text(encoding="utf-8") if CHAMPION.is_file() else "aucun champion")


if __name__ == "__main__":  # pragma: no cover
    main()
