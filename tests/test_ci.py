"""Tests de T11 : le workflow GitHub Actions et le seuil de couverture.

Critère de fin de T11 : le workflow est vert sur `main`, couverture ≥ 95 %. Ces tests
vérifient que le workflow contient bien ce qu'il faut ; le run lui-même se voit dans
l'onglet Actions de GitHub.
"""

from __future__ import annotations

import tomllib
from typing import Any

import pytest
import yaml

from support_agent.config import RACINE


@pytest.fixture(scope="module")
def ci() -> dict[str, Any]:
    texte = (RACINE / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    donnees: dict[str, Any] = yaml.safe_load(texte)
    return donnees


def _commandes(job: dict[str, Any]) -> str:
    return "\n".join(str(etape.get("run", "")) for etape in job["steps"])


def _actions(job: dict[str, Any]) -> list[str]:
    return [str(etape["uses"]).split("@")[0] for etape in job["steps"] if "uses" in etape]


def test_declencheurs_et_securite(ci: dict[str, Any]) -> None:
    # PyYAML (YAML 1.1) lit la clé « on » comme le booléen True
    declencheurs: dict[str, Any] = next(v for k, v in ci.items() if k in ("on", True))
    assert declencheurs["push"]["branches"] == ["main"] and "pull_request" in declencheurs
    assert ci["permissions"] == {"contents": "read"}
    assert ci["concurrency"]["cancel-in-progress"] is True


def test_job_tests(ci: dict[str, Any]) -> None:
    job = ci["jobs"]["tests"]
    run = _commandes(job)
    assert job["timeout-minutes"] <= 30
    assert "pip install -r requirements-dev.lock" in run  # versions exactes
    assert "ruff check ." in run
    assert "mypy support_agent tests" in run  # les tests sont typés aussi
    assert "pytest --cov=support_agent" in run
    python = next(e for e in job["steps"] if "setup-python" in str(e.get("uses", "")))
    assert python["with"]["python-version"] == "3.11"


def test_seuil_de_couverture() -> None:
    projet = tomllib.loads((RACINE / "pyproject.toml").read_text(encoding="utf-8"))
    assert projet["tool"]["coverage"]["report"]["fail_under"] == 95


def test_job_docker(ci: dict[str, Any]) -> None:
    job = ci["jobs"]["docker"]
    assert job["needs"] == ["tests", "modele"]  # tests verts et modèle entraîné
    assert "docker/build-push-action" in _actions(job)
    construction = next(e for e in job["steps"] if "build-push-action" in str(e.get("uses")))
    assert construction["with"]["tags"] == "agent-support-info:latest"  # nom de compose
    assert construction["with"]["load"] is True
    run = _commandes(job)
    assert "docker compose up -d --no-build" in run
    for verification in ("/health", '"status":"ok"', "8501/_stcore/health", "id -u)\" = 1000",
                         "= 401", "= 503", "support_agent.comptes ajouter",
                         "/login", "Authorization: Bearer", "::add-mask::"):
        assert verification in run, verification
    # sans jeton (401) avant la connexion, puis connecté sans modèle (503)
    assert run.index("= 401") < run.index("/login") < run.index("= 503")


def test_journaux_et_nettoyage(ci: dict[str, Any]) -> None:
    etapes = ci["jobs"]["docker"]["steps"]
    journaux = next(e for e in etapes if "logs" in str(e.get("run", "")))
    assert journaux["if"] == "failure()"
    # T23 : avec les profils, sinon chroma et ollama resteraient lancés
    assert etapes[-1]["if"] == "always()"
    assert etapes[-1]["run"] == "docker compose --profile rag --profile llm down -v"
    assert "--profile rag --profile llm logs" in journaux["run"]


def test_profils_rag_et_llm_dans_docker(ci: dict[str, Any]) -> None:
    """T23 : ingestion dans le serveur ChromaDB, recherche par l'API, réseaux isolés, Ollama
    avec un petit modèle et une sortie structurée validée depuis le conteneur de l'API."""
    job = ci["jobs"]["docker"]
    run = _commandes(job)
    for attendu in ("--profile rag --profile llm --profile mlflow --profile train config -q",
                    "--profile rag up -d --no-build chroma", "--profile rag run --rm index",
                    "/kb/recherche", "GUIDE-IMPRESSION", 'test "$ui_chroma" = injoignable',
                    'test "$ports_chroma" = 0', "--profile llm run --rm ollama-modele",
                    "support_agent.rag.llm --verifier"):
        assert attendu in run, attendu
    assert run.index("/kb/recherche") < run.index("gestion_secrets creer --force")
    llm = next(e for e in job["steps"] if "Profil llm" in str(e.get("name")))
    assert llm["env"]["OLLAMA_MODELE"] == "qwen2.5:0.5b"
    construction = next(e for e in job["steps"] if "build-push-action" in str(e.get("uses")))
    assert construction["with"]["build-args"] == "MAJ_SECURITE=${{ github.run_id }}"


def test_noms_des_conteneurs_correspondent_a_compose(ci: dict[str, Any]) -> None:
    compose = yaml.safe_load((RACINE / "docker-compose.yml").read_text(encoding="utf-8"))
    run = _commandes(ci["jobs"]["docker"])
    for service in ("api", "ui"):
        assert f"{compose['name']}-{service}-1" in run


def test_job_modele(ci: dict[str, Any]) -> None:
    job = ci["jobs"]["modele"]
    assert job["needs"] == "tests"
    run = _commandes(job)
    # T19 : le pipeline DVC (dvc.yaml) enchaîne construire → train → evaluer → bilan
    ordre = ["support_agent.datasets.construire", "dvc add data/raw", "dvc repro",
             "dvc status", "support_agent.predict", "support_agent.rapport_ci --verifier",
             "dvc dag --md", "support_agent.registre rapport"]
    positions = [run.index(commande) for commande in ordre]
    assert positions == sorted(positions)  # dans cet ordre
    assert "GITHUB_STEP_SUMMARY" in run  # résultats visibles dans l'onglet Summary
    assert "independant" not in run  # le jeu indépendant reste réservé à T12
    rapport = next(e for e in job["steps"] if "rapport_ci" in str(e.get("run", "")))
    assert rapport["shell"] == "bash"  # pipefail : l'échec passe à travers « tee »


def test_base_vectorielle_construite_avant_la_recherche(ci: dict[str, Any]) -> None:
    """Correctif de la CI 1.1.0 : data/chroma n'est pas une sortie DVC, « dvc repro » ne
    reconstruit donc pas la base sur un runner neuf ; la recherche échouait (« base
    vectorielle vide »). L'ingestion est lancée après « dvc status » (pipeline vérifié) et
    avant la recherche, et son résumé doit rester celui de dvc.lock."""
    noms = [str(e.get("run", "")) for e in ci["jobs"]["modele"]["steps"]]
    statut = next(i for i, n in enumerate(noms) if "dvc status" in n)
    ingestion = next(i for i, n in enumerate(noms) if "support_agent.rag.ingestion" in n)
    recherche = next(i for i, n in enumerate(noms) if "support_agent.rag.recherche" in n)
    assert statut < ingestion < recherche
    assert "git diff --exit-code models/index_kb.json" in noms[ingestion]


def test_caches_enregistres_juste_apres_les_telechargements(ci: dict[str, Any]) -> None:
    etapes = ci["jobs"]["modele"]["steps"]
    noms = [str(e.get("uses", "")) + str(e.get("run", "")) for e in etapes]
    construire = next(i for i, n in enumerate(noms) if "datasets.construire" in n)
    entrainer = next(i for i, n in enumerate(noms) if n.strip() == "dvc repro")
    assert "actions/cache/save" in noms[construire + 1]  # avant l'entraînement
    assert construire + 1 < entrainer
    assert etapes[construire]["if"] == "steps.brutes.outputs.cache-hit != 'true'"
    sauvegarde = etapes[construire + 1]
    assert sauvegarde["with"]["path"] == "data/raw"


def test_modele_telechargeable_et_utilise_par_docker(ci: dict[str, Any]) -> None:
    envoi = next(e for e in ci["jobs"]["modele"]["steps"]
                 if "upload-artifact" in str(e.get("uses", ""))
                 and e["with"]["name"] == "modele")
    assert "models/support.joblib" in envoi["with"]["path"]
    run = _commandes(ci["jobs"]["docker"])
    assert "docker compose cp modele-ci/models/support.joblib" in run
    assert '"modele_charge":true' in run and "KB-NET-01" in run


def test_compte_de_la_ci_respecte_les_regles(ci: dict[str, Any]) -> None:
    """Le compte créé par la CI doit être accepté (un nom trop court faisait tout échouer)."""
    import re

    from support_agent import comptes

    run = _commandes(ci["jobs"]["docker"])
    nom = re.search(r"comptes ajouter (\S+) --role", run)
    assert nom is not None and comptes._NOM.match(nom.group(1)), nom
    assert f'\\"nom\\":\\"{nom.group(1)}\\"' in run  # même nom à la connexion


# --- T16 : paquets et Release --------------------------------------------------------------


def test_job_paquet(ci: dict[str, Any]) -> None:
    job = ci["jobs"]["paquet"]
    assert job["needs"] == ["tests", "modele"]  # tests verts, modèle entraîné disponible
    run = _commandes(job)
    ordre = ["python -m build --outdir dist", "python -m venv", "dist/*.whl",
             "support-agent-comptes ajouter", "support-agent-api --port 8000",
             "support-agent-ui --port 8501", '"id":"KB-NET-01"', "GITHUB_STEP_SUMMARY"]
    positions = [run.index(x) for x in ordre]
    assert positions == sorted(positions)  # construit, installé à neuf, lancé, vérifié
    assert "download.pytorch.org/whl/cpu" in run  # torch CPU : comme requirements.txt
    assert 'cd "$RUNNER_TEMP/ailleurs"' in run and "site-packages" in run  # hors du projet
    assert "pip install -e" not in run  # surtout pas le code du dépôt
    envoi = next(e for e in job["steps"] if "upload-artifact" in str(e.get("uses", "")))
    assert envoi["with"] == {"name": "paquets", "path": "dist/"}


def test_release_seulement_sur_un_tag(ci: dict[str, Any]) -> None:
    declencheurs: dict[str, Any] = next(v for k, v in ci.items() if k in ("on", True))
    assert declencheurs["push"]["tags"] == ["v*"]
    job = ci["jobs"]["release"]
    assert job["if"] == "startsWith(github.ref, 'refs/tags/v')"
    assert job["needs"] == ["paquet", "docker", "exe"]  # tout le reste doit être vert
    assert job["permissions"] == {"contents": "write"}  # seul job qui écrit
    assert ci["permissions"] == {"contents": "read"}
    for nom, autre in ci["jobs"].items():
        if nom != "release":
            assert "permissions" not in autre, nom
    run = _commandes(job)
    assert run.index('test "$GITHUB_REF_NAME" = "v$version"') < run.index("gh release create")
    assert "--verify-tag" in run and "dist/*" in run and "--prerelease" in run
    noms = [e["with"]["name"] for e in job["steps"] if "download-artifact" in str(e.get("uses"))]
    assert noms == ["paquets", "exe"]  # .whl, .tar.gz et zip de l'exe joints
    assert 'SupportAgent-"$version"-windows.zip' in run


def test_extraction_de_la_version_comme_dans_la_release(ci: dict[str, Any]) -> None:
    """La commande sed de la Release doit lire la même version que le paquet."""
    import re

    from support_agent import __version__

    run = _commandes(ci["jobs"]["release"])
    motif = re.search(r"sed -n 's/(.*)/\\1/p'", run)
    assert motif is not None
    regex = motif.group(1).replace("\\(", "(").replace("\\)", ")")  # sed -> Python
    lignes = (RACINE / "support_agent" / "__init__.py").read_text(encoding="utf-8").splitlines()
    ligne = next(x for x in lignes if x.startswith("__version__"))
    trouve = re.match(regex, ligne)
    assert trouve is not None and trouve.group(1) == __version__


# --- T17 : exécutable Windows --------------------------------------------------------------


def test_job_exe(ci: dict[str, Any]) -> None:
    job = ci["jobs"]["exe"]
    assert job["runs-on"] == "windows-latest" and job["needs"] == ["tests", "modele"]
    run = _commandes(job)
    ordre = ["pip install -r requirements-dev.lock", 'pip install "pyinstaller==6.22.3"',
             "SentenceTransformer(", "pyinstaller windows/SupportAgent.spec",
             "SupportAgent.exe", '"modele_charge":true', "comptes_demo.txt", "/login",
             '"id":"KB-NET-01"', "7z a -tzip", "GITHUB_STEP_SUMMARY"]
    positions = [run.index(x) for x in ordre]
    assert positions == sorted(positions)  # construit, lancé, vérifié, zippé
    assert 'PATH="/c/Windows/System32:/c/Windows:/usr/bin"' in run  # sans Python
    assert "--sans-navigateur" in run and "::add-mask::" in run
    # Git Bash sous Windows n'a pas /dev/stderr (le 1er run a échoué sur `tee /dev/stderr`)
    assert "/dev/stderr" not in run
    envoi = next(e for e in job["steps"] if "upload-artifact" in str(e.get("uses", "")))
    assert envoi["with"] == {"name": "exe", "path": "exe/"}


def test_notes_de_version(ci: dict[str, Any]) -> None:
    """Chaque version publiée a sa page de notes, utilisée par le job release."""
    from support_agent import __version__

    run = _commandes(ci["jobs"]["release"])
    assert '--notes-file "docs/releases/$GITHUB_REF_NAME.md"' in run
    assert run.index('test -s "docs/releases/v$version.md"') < run.index("gh release create")
    notes = RACINE / "docs" / "releases" / f"v{__version__}.md"
    texte = notes.read_text(encoding="utf-8")
    for section in ("### Ajouté", "### Installation", "### Résultats", "### Limites connues"):
        assert section in texte, section
    assert f"## {__version__}" in texte and __version__ in texte.split("### Installation")[1]


def test_mlflow_dans_la_ci(ci: dict[str, Any]) -> None:
    """T20 : le pipeline passe par le registre (seuils bloquants) ; base MLflow téléchargeable."""
    import yaml

    etapes = ci["jobs"]["modele"]["steps"]
    pipeline = next(e for e in etapes if str(e.get("run", "")).strip() == "dvc repro")
    assert "registre" in pipeline["name"]
    dvc_yaml = yaml.safe_load((RACINE / "dvc.yaml").read_text(encoding="utf-8"))
    assert dvc_yaml["stages"]["registre"]["cmd"] == "python -m support_agent.registre enregistrer"
    envoi = next(e for e in etapes if e.get("with", {}).get("name") == "mlflow")
    assert "mlflow.db" in envoi["with"]["path"] and envoi["if"] == "always()"


def test_image_multi_etapes_dans_la_ci(ci: dict[str, Any]) -> None:
    """T21 : taille et couches de l'image dans Summary ; échec si pip est dans l'image."""
    etapes = ci["jobs"]["docker"]["steps"]
    construction = next(e for e in etapes if "build-push-action" in str(e.get("uses")))
    assert construction["with"]["cache-to"] == "type=gha,mode=max"  # couches de builder
    controle = next(e for e in etapes if "T21" in str(e.get("name", "")))
    assert etapes.index(controle) == etapes.index(construction) + 1
    run = controle["run"]
    assert "docker history" in run and "GITHUB_STEP_SUMMARY" in run
    assert 'test "$pip_present" = non' in run


def test_securite_docker_dans_la_ci(ci: dict[str, Any]) -> None:
    """T22 : hadolint, Trivy, secret créé, conteneurs contrôlés, jeton et rotation."""
    etapes = ci["jobs"]["docker"]["steps"]
    noms = [str(e.get("name", e.get("uses", ""))) for e in etapes]

    def position(debut: str) -> int:
        return next(i for i, n in enumerate(noms) if n.startswith(debut))

    def run(debut: str) -> str:
        return str(etapes[position(debut)]["run"])

    assert position("Dockerfile vérifié par hadolint") < position("Construction de l'image")
    assert position("Construction de l'image") < position("Vulnérabilités") \
        < position("Secret JWT") < position("Démarrage") < position("Conteneurs conformes") \
        < position("L'agent répond") < position("Rotation du secret")
    assert "hadolint/hadolint:v2" in run("Dockerfile vérifié")
    trivy = run("Vulnérabilités")
    assert "--exit-code 1" in trivy and "--severity CRITICAL,HIGH" in trivy
    assert "--ignore-unfixed" in trivy and ".trivyignore" in trivy
    secret = run("Secret JWT")
    assert "gestion_secrets creer" in secret and "gestion_secrets verifier" in secret
    conteneurs = run("Conteneurs conformes")
    for controle in ("ReadonlyRootfs", "CapDrop", "SecurityOpt", "^JWT_SECRET=",
                     "/run/secrets/jwt_secret", "id -u"):
        assert controle in conteneurs
    assert "Bearer $JETON" in run("L'agent répond")  # jeton d'avant le redémarrage
    rotation = run("Rotation du secret")
    assert "creer --force" in rotation and 'test "$code" = 401' in rotation


def test_gestion_des_tickets_dans_docker(ci: dict[str, Any]) -> None:
    """T24 : un technicien assigne, résout (note obligatoire), l'employé rouvre ; export CSV."""
    job = ci["jobs"]["docker"]
    etape = next(e for e in job["steps"] if "(T24)" in str(e.get("name")))
    run = etape["run"]
    for attendu in ("--role technicien --mot-de-passe-stdin", "::add-mask::$MDP_TECH",
                    '{"assigne":"ci-tech","statut":"en_cours"}', 'test "$sans_note" = 409',
                    'test "$employe_patch" = 403', "/rouvrir", "/tickets/export.csv",
                    "creation → assignation → statut → statut → reouverture"):
        assert attendu in run, attendu
    noms = [str(e.get("name")) for e in job["steps"]]
    assert noms.index(etape["name"]) < next(i for i, n in enumerate(noms) if "Rotation" in n)


def test_evaluation_et_securite_du_rag(ci: dict[str, Any]) -> None:
    """T26 : seuils de la recherche et de la sécurité dans le pipeline (job modele) ; 38
    attaques jouées contre le LLM dans Docker, échec si une seule réussit (job docker)."""
    modele = _commandes(ci["jobs"]["modele"])
    assert "dvc repro" in modele
    assert "support_agent.rag.evaluation --rapport" in modele
    assert "support_agent.rag.attaques --rapport" in modele
    docker = _commandes(ci["jobs"]["docker"])
    assert "support_agent.rag.evaluation --llm -n 6" in docker
    assert "support_agent.rag.attaques --llm" in docker
    assert "Attaques réussies" in docker
