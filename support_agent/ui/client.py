"""Client HTTP de l'API, utilisé par l'interface."""

from __future__ import annotations

from typing import Any

import httpx

from support_agent.config import get_settings


class ErreurAPI(RuntimeError):
    """L'API est injoignable ou a renvoyé une erreur ; le message est lisible tel quel."""


class ErreurAuthentification(ErreurAPI):
    """401 : pas connecté, jeton faux ou expiré. L'interface revient à l'écran de connexion."""


class ClientAPI:
    def __init__(self, url: str | None = None, jeton: str | None = None,
                 transport: httpx.BaseTransport | None = None, timeout: float = 30) -> None:
        entetes = {"Authorization": f"Bearer {jeton}"} if jeton else {}
        self._http = httpx.Client(base_url=url or get_settings().api_url, headers=entetes,
                                  timeout=timeout, transport=transport)

    def _appel(self, methode: str, chemin: str, **kw: Any) -> dict[str, Any]:
        try:
            r = self._http.request(methode, chemin, **kw)
        except httpx.HTTPError as e:
            raise ErreurAPI(f"API injoignable ({self._http.base_url}) : lancez "
                            "`uvicorn support_agent.api.main:app`") from e
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail", r.text)
            except ValueError:
                detail = r.text
            classe = ErreurAuthentification if r.status_code == 401 else ErreurAPI
            raise classe(f"Erreur {r.status_code} : {detail}")
        donnees: dict[str, Any] = r.json()
        return donnees

    def login(self, nom: str, mot_de_passe: str) -> dict[str, Any]:
        """Jeton JWT, nom et rôle ; ErreurAuthentification si refusé."""
        return self._appel("POST", "/login", json={"nom": nom, "mot_de_passe": mot_de_passe})

    def sante(self) -> dict[str, Any]:
        return self._appel("GET", "/health")

    def assist_csv(self, contenu: bytes) -> dict[str, Any]:
        """Envoie un fichier CSV de tickets à /assist/csv (classement + tri)."""
        return self._appel("POST", "/assist/csv", content=contenu,
                           headers={"Content-Type": "text/csv"})

    def stats(self) -> dict[str, Any]:
        return self._appel("GET", "/stats")

    def feedback(self, conversation_id: str, utile: bool, commentaire: str = ""
                 ) -> dict[str, Any]:
        return self._appel("POST", "/feedback", json={
            "conversation_id": conversation_id, "utile": utile, "commentaire": commentaire})

    def ticket(self, ident: str) -> dict[str, Any]:
        return self._appel("GET", f"/tickets/{ident}")

    def chat(self, message: str | None = None, conversation_id: str | None = None,
             action: str | None = None) -> dict[str, Any]:
        corps = {"message": message, "conversation_id": conversation_id, "action": action}
        return self._appel("POST", "/chat", json={k: v for k, v in corps.items() if v})
