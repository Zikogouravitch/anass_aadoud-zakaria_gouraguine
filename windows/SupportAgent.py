"""Point d'entrée de SupportAgent.exe (PyInstaller) : voir support_agent/lanceur.py."""

import multiprocessing

from support_agent.lanceur import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # obligatoire pour un exécutable gelé sous Windows
    main()
