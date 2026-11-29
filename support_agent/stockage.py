"""Conversations en mémoire, avec un journal JSON Lines dans tickets/ (hors Git).

Au démarrage, le journal est relu : chaque conversation reprend son dernier état. Un
redémarrage de l'API ne perd donc ni les conversations en cours ni les statistiques.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

from support_agent.config import TICKETS
from support_agent.conversation import Conversation


class Conversations:
    def __init__(self, journal: Path | None = TICKETS / "conversations.jsonl") -> None:
        self._donnees: dict[str, Conversation] = {}
        self._verrou = threading.Lock()
        self.journal = journal
        if journal is not None and journal.exists():
            for ligne in journal.read_text(encoding="utf-8").splitlines():
                if ligne.strip():
                    conv = Conversation.depuis_dict(json.loads(ligne))
                    self._donnees[conv.id] = conv  # la dernière ligne d'un id fait foi

    def nouvelle(self) -> Conversation:
        conv = Conversation()
        with self._verrou:
            self._donnees[conv.id] = conv
        return conv

    def obtenir(self, ident: str) -> Conversation | None:
        with self._verrou:
            return self._donnees.get(ident)

    def toutes(self) -> list[Conversation]:
        with self._verrou:
            return list(self._donnees.values())

    def enregistrer(self, conv: Conversation) -> None:
        """Ajoute l'état courant au journal (une ligne par tour : rejouable et auditable)."""
        if self.journal is None:
            return
        self.journal.parent.mkdir(parents=True, exist_ok=True)
        with self._verrou, self.journal.open("a", encoding="utf-8") as f:
            f.write(json.dumps(conv.en_dict(), ensure_ascii=False) + "\n")

    def __len__(self) -> int:
        return len(self._donnees)
