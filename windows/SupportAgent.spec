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

caches = (collect_submodules("support_agent") + collect_submodules("uvicorn")
          + collect_submodules("streamlit.runtime") + ["sklearn.svm", "sklearn.calibration"])

a = Analysis(  # noqa: F821
    [str(RACINE / "windows" / "SupportAgent.py")],
    pathex=[str(RACINE)],
    datas=donnees,
    hiddenimports=caches,
    excludes=["tkinter", "matplotlib", "IPython", "pytest", "mypy", "ruff", "PyInstaller",
              "torch.utils.tensorboard", "tensorboard", "torchvision", "jupyter", "notebook"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz, a.scripts, [], exclude_binaries=True, name="SupportAgent", console=True,
    icon=str(RACINE / "windows" / "SupportAgent.ico"), upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="SupportAgent", upx=False)  # noqa: F821
