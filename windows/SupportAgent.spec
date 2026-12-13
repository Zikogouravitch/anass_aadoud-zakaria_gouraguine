# -*- mode: python ; coding: utf-8 -*-
# Exécutable Windows (T17) : pyinstaller windows/SupportAgent.spec --noconfirm
#
# Variables à fournir (voir README, section « Exécutable Windows ») :
#   SUPPORT_AGENT_MODELE  chemin de models/support.joblib (modèle entraîné)
#   SUPPORT_AGENT_HF      dossier HF_HOME où MiniLM a été téléchargé (hub/models--...)
# Résultat : dist/SupportAgent/SupportAgent.exe (+ dossier _internal) ; rien n'est
# téléchargé au lancement, Python n'est pas nécessaire sur le poste.
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

RACINE = Path(SPECPATH).parent  # noqa: F821 (variable fournie par PyInstaller)
MODELE = Path(os.environ["SUPPORT_AGENT_MODELE"])
HF = Path(os.environ["SUPPORT_AGENT_HF"])
for chemin in (MODELE, HF / "hub"):
    if not chemin.exists():
        raise SystemExit(f"{chemin} absent : voir l'en-tête de ce fichier")

donnees = [
    # mêmes emplacements que dans le paquet .whl (support_agent/donnees/)
    (str(RACINE / "data" / "sample"), "support_agent/donnees/sample"),
    (str(RACINE / "data" / "eval"), "support_agent/donnees/eval"),
    (str(RACINE / ".streamlit" / "config.toml"), "support_agent/donnees/streamlit"),
    # Streamlit exécute app.py depuis un vrai fichier
    (str(RACINE / "support_agent" / "ui" / "app.py"), "support_agent/ui"),
    (str(MODELE), "models"),
    (str(HF / "hub"), "huggingface/hub"),
]
donnees += collect_data_files("streamlit")
for paquet in ("streamlit", "torch", "transformers", "tokenizers", "huggingface-hub",
               "safetensors", "sentence-transformers", "tqdm", "regex", "requests",
               "packaging", "filelock", "numpy", "pyyaml", "scikit-learn", "fastapi",
               "pydantic", "uvicorn", "altair", "pandas"):
    donnees += copy_metadata(paquet)  # versions vérifiées par importlib.metadata

# Tous les modules du projet, lus dans les fichiers sources. collect_submodules sur le paquet
# l'importait : sans « pip install -e . » (cas de la CI), il ne trouvait rien et
# l'interface (support_agent.ui.*, importée seulement par app.py) manquait dans l'exe 1.0.0.
# Seul le registre MLflow (outil de la CI, T20) reste dehors : il tirerait MLflow dans l'exe.
HORS_EXE = {"support_agent.registre"}
MODULES = sorted(
    nom for nom in (".".join(p.relative_to(RACINE).with_suffix("").parts).removesuffix(".__init__")
                    for p in (RACINE / "support_agent").rglob("*.py"))
    if nom not in HORS_EXE)
# uvicorn >= 0.49 : loops, protocols, lifespan et middleware n'ont plus de __init__.py ;
# collect_submodules sur uvicorn ne les voit plus, et l'API de l'exe s'arrêtait au démarrage
# (« No module named 'uvicorn.loops' », uvicorn les importe par leur nom). Ils sont lus
# dans les fichiers, comme les modules du projet.
import uvicorn  # noqa: E402

DOSSIER_UVICORN = Path(uvicorn.__file__).parent
UVICORN = sorted(
    ".".join(("uvicorn", *p.relative_to(DOSSIER_UVICORN).with_suffix("").parts)).removesuffix(".__init__")
    for p in DOSSIER_UVICORN.rglob("*.py"))
caches = (MODULES + UVICORN + collect_submodules("streamlit.runtime")
          + ["sklearn.svm", "sklearn.calibration"])

a = Analysis(  # noqa: F821
    [str(RACINE / "windows" / "SupportAgent.py")],
    pathex=[str(RACINE)],
    datas=donnees,
    hiddenimports=caches,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "mypy", "ruff", "PyInstaller",
              "torch.utils.tensorboard", "tensorboard", "torchvision", "jupyter", "notebook",
              # T23 : ChromaDB (et ses dépendances : onnxruntime, grpcio, kubernetes...) reste
              # hors de l'exe ; la recherche vectorielle y répond « indisponible », le chat
              # marche comme en 1.0.0 (articles de la base)
              "chromadb"],
    noarchive=False,
)
# Un module du projet absent de l'exe le casserait au lancement : la construction s'arrête.
# idem pour les modules qu'uvicorn importe par leur nom (boucle, protocoles HTTP, lifespan)
VITAUX = {"uvicorn.loops.auto", "uvicorn.loops.asyncio", "uvicorn.protocols.http.auto",
          "uvicorn.protocols.http.h11_impl", "uvicorn.lifespan.on"}
manquants = sorted((set(MODULES) | VITAUX) - {nom for nom, *_ in a.pure})
if manquants:
    raise SystemExit(f"modules du projet absents de l'exe : {manquants}")
print(f"exe : {len(MODULES)} modules du projet inclus")
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts, [], exclude_binaries=True, name="SupportAgent", console=True,
    icon=str(RACINE / "windows" / "SupportAgent.ico"), upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="SupportAgent", upx=False)  # noqa: F821
