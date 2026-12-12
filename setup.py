"""Construction des paquets (T16) : `python -m build` produit le .whl et le .tar.gz.

Toute la configuration est dans pyproject.toml. Ce fichier ajoute seulement, au moment de la
construction, les fichiers en lecture seule dont l'application a besoin une fois installée,
sans les déplacer dans le dépôt (la doc et la CI les cherchent dans data/ et .streamlit/) :

    data/sample/*        ->  support_agent/donnees/sample/   (base de connaissances…)
    data/eval/*          ->  support_agent/donnees/eval/     (jeux d'évaluation)
    .streamlit/config.toml -> support_agent/donnees/streamlit/config.toml   (thème)
    kb/*.md              ->  support_agent/donnees/kb/       (guides de la base vectorielle, T23)
"""

from __future__ import annotations

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py

ICI = Path(__file__).resolve().parent
RESSOURCES = {"data/sample": "sample", "data/eval": "eval", ".streamlit": "streamlit",
              "kb": "kb"}
EXTENSIONS = {".csv", ".json", ".toml", ".md"}


class AvecRessources(build_py):  # type: ignore[misc]
    def run(self) -> None:
        super().run()
        cible = Path(self.build_lib) / "support_agent" / "donnees"
        for source, nom in RESSOURCES.items():
            dossier = ICI / source
            if not dossier.is_dir():
                raise SystemExit(f"{source} absent : impossible de construire le paquet")
            for fichier in sorted(dossier.iterdir()):
                if fichier.suffix in EXTENSIONS:
                    (cible / nom).mkdir(parents=True, exist_ok=True)
                    shutil.copy2(fichier, cible / nom / fichier.name)


setup(cmdclass={"build_py": AvecRessources})
