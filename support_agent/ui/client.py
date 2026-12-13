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

    def _requete(self, methode: str, chemin: str, **kw: Any) -> httpx.Response:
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
        return r

    def _appel(self, methode: str, chemin: str, **kw: Any) -> Any:
        return self._requete(methode, chemin, **kw).json()

    # --- LLM local (Ollama) : état et bouton du technicien ---------------------------------

    def etat_llm(self) -> dict[str, Any]:
        resultat: dict[str, Any] = self._appel("GET", "/llm")
        return resultat

    def changer_llm(self, actif: bool) -> dict[str, Any]:
        resultat: dict[str, Any] = self._appel("PUT", "/llm", json={"actif": actif})
        return resultat

    # --- T24 : gestion des tickets ---------------------------------------------------------

    def tickets(self, statut: str | None = None, assigne: str | None = None,
                non_assignes: bool = False, en_retard: bool | None = None,
                limite: int = 500) -> list[dict[str, Any]]:
        """File des tickets (technicien), avec les filtres de l'API."""
        params: dict[str, Any] = {"limite": limite}
        if statut:
            params["statut"] = statut
        if assigne:
            params["assigne"] = assigne
        if non_assignes:
            params["non_assignes"] = "true"
        if en_retard is not None:
            params["en_retard"] = "true" if en_retard else "false"
        resultat: list[dict[str, Any]] = self._appel("GET", "/tickets", params=params)
        return resultat

    def mes_tickets(self) -> list[dict[str, Any]]:
        resultat: list[dict[str, Any]] = self._appel("GET", "/mes-tickets")
        return resultat

    def maj_ticket(self, ident: str, statut: str | None = None, note: str = "",
                   assigne: str | None = None) -> dict[str, Any]:
        corps: dict[str, Any] = {"note": note}
        if statut:
            corps["statut"] = statut
        if assigne is not None:
            corps["assigne"] = assigne
        return dict(self._appel("PATCH", f"/tickets/{ident}", json=corps))

    def commenter(self, ident: str, texte: str) -> dict[str, Any]:
        return dict(self._appel("POST", f"/tickets/{ident}/commentaires", json={"texte": texte}))

    def rouvrir(self, ident: str, raison: str) -> dict[str, Any]:
        return dict(self._appel("POST", f"/tickets/{ident}/rouvrir", json={"raison": raison}))

    def export_csv(self) -> bytes:
        return self._requete("GET", "/tickets/export.csv").content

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
