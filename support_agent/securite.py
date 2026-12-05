"""Authentification par jeton JWT et contrôle des rôles.

- `POST /login` donne un jeton signé (HS256) valable `JWT_DUREE_MINUTES` minutes (30).
- Chaque appel l'envoie dans l'en-tête `Authorization: Bearer <jeton>`.
- Sans jeton, ou jeton faux ou expiré : 401. Rôle insuffisant : 403.

`JWT_SECRET` signe les jetons : 32 caractères au moins. Dans Docker, il vient du secret
Compose `jwt_secret` (fichier /run/secrets/jwt_secret, monté dans l'API seulement) ; hors
Docker, de l'environnement ou de .env. S'il est vide, un secret aléatoire est tiré au
démarrage : pratique en local, mais les jetons ne survivent pas à un redémarrage de l'API.
"""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from support_agent.comptes import Role
from support_agent.config import get_settings

ALGORITHME = "HS256"
SECRET_MIN = 32
_SECRET_DE_SESSION = secrets.token_urlsafe(48)  # tiré une fois par processus
journal = logging.getLogger(__name__)


@dataclass(frozen=True)
class Utilisateur:
    nom: str
    role: Role

    @property
    def technicien(self) -> bool:
        return self.role == Role.TECHNICIEN


def secret() -> str:
    valeur = get_settings().jwt_secret.get_secret_value()
    if not valeur:
        journal.warning("JWT_SECRET vide : secret aléatoire, les jetons expirent au redémarrage")
        return _SECRET_DE_SESSION
    if len(valeur) < SECRET_MIN:
        raise RuntimeError(f"JWT_SECRET trop court : {SECRET_MIN} caractères au moins")
    return valeur


def creer_jeton(nom: str, role: Role, maintenant: datetime | None = None) -> tuple[str, int]:
    """(jeton, durée de validité en secondes)."""
    debut = maintenant or datetime.now(UTC)
    duree = timedelta(minutes=get_settings().jwt_duree_minutes)
    contenu = {"sub": nom, "role": str(role), "iat": debut, "exp": debut + duree}
    return jwt.encode(contenu, secret(), algorithm=ALGORITHME), int(duree.total_seconds())


def _refus(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail,
                         headers={"WWW-Authenticate": "Bearer"})


def lire_jeton(jeton: str) -> Utilisateur:
    try:
        # l'algorithme est imposé : un jeton « alg: none » ou signé autrement est refusé
        contenu = jwt.decode(jeton, secret(), algorithms=[ALGORITHME],
                             options={"require": ["sub", "role", "exp"]})
        return Utilisateur(str(contenu["sub"]), Role(contenu["role"]))
    except jwt.ExpiredSignatureError as e:
        raise _refus("session expirée : reconnectez-vous") from e
    except (jwt.InvalidTokenError, ValueError) as e:
        raise _refus("jeton invalide") from e


_porteur = HTTPBearer(auto_error=False)


def utilisateur_courant(
    identifiants: Annotated[HTTPAuthorizationCredentials | None, Depends(_porteur)],
) -> Utilisateur:
    if identifiants is None:
        raise _refus("connexion requise : POST /login")
    return lire_jeton(identifiants.credentials)


def technicien(utilisateur: Annotated[Utilisateur, Depends(utilisateur_courant)]) -> Utilisateur:
    if not utilisateur.technicien:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "réservé aux techniciens")
    return utilisateur


UtilisateurDep = Annotated[Utilisateur, Depends(utilisateur_courant)]
TechnicienDep = Annotated[Utilisateur, Depends(technicien)]
