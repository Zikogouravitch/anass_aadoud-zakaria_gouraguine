"""Avis des employés sur l'aide reçue (utile ou non, commentaire facultatif).

Un avis par conversation : un nouvel avis remplace le précédent. Stockage en JSON Lines
(tickets/avis.jsonl, hors Git), relu au démarrage.
"""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from support_agent.config import TICKETS


@dataclass
class Avis:
    conversation_id: str
    utile: bool
    commentaire: str = ""
    etat: str = ""  # état de la conversation au moment de l'avis (resolue, ticket_cree...)
    categorie: str | None = None
    date: str = field(default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds"))

    def en_dict(self) -> dict[str, Any]:
        return asdict(self)


class AvisEmployes:
    """Stockage des avis, un par conversation."""

    def __init__(self, fichier: Path | None = TICKETS / "avis.jsonl") -> None:
        self.fichier = fichier
        self._verrou = threading.Lock()
        self._donnees: dict[str, Avis] = {}
        if fichier is not None and fichier.exists():
            for ligne in fichier.read_text(encoding="utf-8").splitlines():
                if ligne.strip():
                    a = Avis(**json.loads(ligne))
                    self._donnees[a.conversation_id] = a

    def ajouter(self, avis: Avis) -> Avis:
        with self._verrou:
            self._donnees[avis.conversation_id] = avis
            if self.fichier is not None:
                self.fichier.parent.mkdir(parents=True, exist_ok=True)
                with self.fichier.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(avis.en_dict(), ensure_ascii=False) + "\n")
        return avis

    def tous(self) -> list[Avis]:
        with self._verrou:
            return list(self._donnees.values())

    def __len__(self) -> int:
        return len(self._donnees)
