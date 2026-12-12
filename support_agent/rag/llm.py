"""Client Ollama : LLM local, sans clé ni envoi de données à un tiers.

    python -m support_agent.rag.llm --verifier          # serveur, modèle, sortie structurée
    python -m support_agent.rag.llm "Say hello in one sentence"

Réglages (.env ou environnement) : OLLAMA_URL (http://localhost:11434, Docker :
http://ollama:11434), OLLAMA_MODELE (qwen2.5:3b), OLLAMA_DELAI (secondes).

Deux usages :

- `generer` : texte libre (température 0 et graine fixe : même question, même réponse) ;
- `structure` : réponse contrainte par le schéma JSON d'un modèle Pydantic (paramètre
  `format` d'Ollama), puis VALIDÉE par Pydantic. Une réponse invalide est renvoyée au LLM
  avec l'erreur, une fois ; au-delà, `SortieInvalide` : l'appelant choisit son repli.

Toute erreur de connexion devient `LLMIndisponible` : l'agent doit alors répondre sans LLM.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, Field, ValidationError

from support_agent.config import get_settings

M = TypeVar("M", bound=BaseModel)
GRAINE = 42
COMMANDE_MODELE = "ollama pull {modele}"


class LLMIndisponible(RuntimeError):
    """Serveur Ollama arrêté, injoignable, trop lent, ou modèle non téléchargé."""


class SortieInvalide(ValueError):
    """Le LLM n'a pas produit une réponse conforme au schéma, même après correction."""


@dataclass(frozen=True)
class Generation:
    texte: str
    modele: str
    jetons_entree: int
    jetons_sortie: int
    duree_s: float


class ClientOllama:
    def __init__(self, url: str | None = None, modele: str | None = None,
                 delai: float | None = None,
                 transport: httpx.BaseTransport | None = None) -> None:
        reglages = get_settings()
        self.url = (url or reglages.ollama_url).rstrip("/")
        self.modele = modele or reglages.ollama_modele
        self._http = httpx.Client(base_url=self.url, transport=transport,
                                  timeout=delai or reglages.ollama_delai)

    def _appel(self, methode: str, chemin: str, **kwargs: Any) -> dict[str, Any]:
        try:
            r = self._http.request(methode, chemin, **kwargs)
        except httpx.HTTPError as e:  # connexion refusée, délai dépassé...
            raise LLMIndisponible(f"Ollama injoignable ({self.url}) : {e}") from e
        if r.status_code == 404 and chemin == "/api/chat":
            raise LLMIndisponible(f"modèle {self.modele} absent : "
                                  + COMMANDE_MODELE.format(modele=self.modele))
        if r.status_code >= 400:
            raise LLMIndisponible(f"Ollama : erreur {r.status_code} {r.text[:200]}")
        donnees: dict[str, Any] = r.json()
        return donnees

    def etat(self) -> dict[str, Any]:
        """Version du serveur, modèles téléchargés, et si le modèle choisi en fait partie."""
        version = self._appel("GET", "/api/version").get("version", "?")
        modeles = sorted(m["name"] for m in self._appel("GET", "/api/tags").get("models", []))
        nom = self.modele if ":" in self.modele else f"{self.modele}:latest"
        return {"url": self.url, "version": version, "modele": self.modele,
                "modele_present": nom in modeles, "modeles": modeles}

    def disponible(self) -> bool:
        try:
            return bool(self.etat()["modele_present"])
        except LLMIndisponible:
            return False

    def generer(self, messages: list[dict[str, str]], schema: dict[str, Any] | None = None,
                temperature: float = 0.0) -> Generation:
        corps: dict[str, Any] = {
            "model": self.modele, "messages": messages, "stream": False,
            "options": {"temperature": temperature, "seed": GRAINE},
        }
        if schema is not None:
            corps["format"] = schema
        r = self._appel("POST", "/api/chat", json=corps)
        return Generation(texte=str(r.get("message", {}).get("content", "")),
                          modele=str(r.get("model", self.modele)),
                          jetons_entree=int(r.get("prompt_eval_count", 0)),
                          jetons_sortie=int(r.get("eval_count", 0)),
                          duree_s=round(int(r.get("total_duration", 0)) / 1e9, 2))

    def structure(self, messages: list[dict[str, str]], modele: type[M], essais: int = 2
                  ) -> M:
        """Réponse conforme à `modele` (schéma JSON imposé puis validation Pydantic)."""
        schema = modele.model_json_schema()
        historique = list(messages)
        erreur = ""
        for _ in range(max(1, essais)):
            g = self.generer(historique, schema=schema)
            try:
                return modele.model_validate_json(g.texte)
            except ValidationError as e:
                erreur = "; ".join(f"{'.'.join(map(str, x['loc'])) or 'json'}: {x['msg']}"
                                   for x in e.errors()[:5])
                historique += [
                    {"role": "assistant", "content": g.texte},
                    {"role": "user", "content": "Your answer does not match the JSON schema "
                     f"({erreur}). Answer again with valid JSON only."},
                ]
        raise SortieInvalide(f"réponse non conforme au schéma {modele.__name__} : {erreur}")

    def fermer(self) -> None:
        self._http.close()


class Verification(BaseModel):
    """Petit schéma pour vérifier la sortie structurée de bout en bout."""

    ok: bool
    mot: str = Field(max_length=20)


def verifier(client: ClientOllama) -> dict[str, Any]:
    etat = client.etat()
    if not etat["modele_present"]:
        raise LLMIndisponible(f"modèle {client.modele} absent : "
                              + COMMANDE_MODELE.format(modele=client.modele))
    v = client.structure([{"role": "user", "content":
                           'Reply with JSON: ok set to true and mot set to "pong".'}],
                         Verification)
    return {**etat, "structure": v.model_dump()}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Client Ollama : vérification ou génération.")
    p.add_argument("prompt", nargs="?", help="texte à envoyer au LLM")
    p.add_argument("--verifier", action="store_true",
                   help="serveur joignable, modèle présent, sortie structurée valide")
    p.add_argument("--url", default=None)
    p.add_argument("--modele", default=None)
    args = p.parse_args(argv)
    if not args.verifier and not args.prompt:
        p.error("donner un prompt ou --verifier")
    client = ClientOllama(args.url, args.modele)
    try:
        if args.verifier:
            print(json.dumps(verifier(client), ensure_ascii=False, indent=2))
        else:
            g = client.generer([{"role": "user", "content": args.prompt}])
            print(g.texte)
            print(f"({g.modele} · {g.jetons_entree} + {g.jetons_sortie} jetons · "
                  f"{g.duree_s} s)", file=sys.stderr)
    except (LLMIndisponible, SortieInvalide) as e:
        print(f"ÉCHEC : {e}", file=sys.stderr)
        return 1
    finally:
        client.fermer()
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
