"""Contrats d'échange de l'API (validation Pydantic)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from support_agent.comptes import Role
from support_agent.conversation import Action, Etat
from support_agent.tickets import Statut

TAILLE_MAX = 2000


def _nettoyer(v: str | None) -> str | None:
    if v is None:
        return None
    v = " ".join(v.split())
    return v or None


class PredictRequete(BaseModel):
    text: str = Field(min_length=1, max_length=TAILLE_MAX,
                      examples=["My VPN keeps disconnecting every 10 minutes"])

    @field_validator("text")
    @classmethod
    def non_vide(cls, v: str) -> str:
        v = _nettoyer(v) or ""
        if not v:
            raise ValueError("le texte est vide")
        return v


class Article(BaseModel):
    id: str
    titre: str
    categorie: str
    score: float
    etapes: list[str]
    escalade_si: str


class PredictReponse(BaseModel):
    texte: str
    categorie: str
    categorie_probable: str
    confiance: float
    priorite: str
    critique: bool
    articles: list[Article]
    alternatives: list[dict[str, Any]]
    raison: str = ""


class ChatRequete(BaseModel):
    conversation_id: str | None = Field(default=None, max_length=64)
    message: str | None = Field(default=None, max_length=TAILLE_MAX,
                                examples=["My VPN keeps disconnecting"])
    action: Action | None = None

    @field_validator("message")
    @classmethod
    def nettoyer(cls, v: str | None) -> str | None:
        return _nettoyer(v)

    @model_validator(mode="after")
    def message_ou_action(self) -> ChatRequete:
        if self.message is None and self.action is None:
            raise ValueError("il faut un message ou une action")
        if self.action is not None and self.conversation_id is None:
            raise ValueError("une action demande un conversation_id")
        return self


class ChatReponse(BaseModel):
    conversation_id: str
    etat: Etat
    message: str
    prediction: dict[str, Any] | None = None
    article: Article | None = None
    tentative: int = 0
    actions: list[str] = []
    brouillon_ticket: dict[str, Any] | None = None
    ticket: dict[str, Any] | None = None
    # T25 : réponse générée (RAG) : documents cités ; statut de la génération
    sources: list[dict[str, Any]] = []
    generation: str = ""


class TicketCreation(BaseModel):
    """Confirmation de l'employé : crée le ticket pré-rempli de la conversation."""

    conversation_id: str = Field(min_length=1, max_length=64)


class TicketReponse(BaseModel):
    id: str
    conversation_id: str
    categorie: str
    categorie_probable: str | None
    priorite: str
    critique: bool
    groupe: str
    delai: str
    motif: str | None
    description: str
    articles_essayes: list[str]
    tentatives: int
    statut: Statut
    cree_le: str
    maj_le: str
    auteur: str = ""
    note: str
    # T24 : gestion du ticket
    assigne: str = ""
    echeance: str = ""
    pris_en_charge_le: str = ""
    resolu_le: str = ""
    en_retard: bool = False
    historique: list[dict[str, str]] = []
    resume: str = ""
    details: dict[str, Any] = {}


class AssistRequete(BaseModel):
    """Lot de messages à classer (version JSON de /assist)."""

    textes: list[str] = Field(min_length=1, max_length=2000)

    @field_validator("textes")
    @classmethod
    def verifier(cls, v: list[str]) -> list[str]:
        if any(len(t) > TAILLE_MAX for t in v):
            raise ValueError(f"un message dépasse {TAILLE_MAX} caractères")
        if not any(t.strip() for t in v):
            raise ValueError("aucun message non vide")
        return v


class LigneAssist(BaseModel):
    ligne: int
    text: str
    categorie: str
    categorie_probable: str
    confiance: float
    priorite: str
    critique: bool
    groupe: str
    delai: str
    article: str
    titre_article: str
    technicien_requis: bool
    raison: str


class AssistReponse(BaseModel):
    resume: dict[str, Any]
    lignes: list[LigneAssist]


class AvisRequete(BaseModel):
    conversation_id: str = Field(min_length=1, max_length=64)
    utile: bool
    commentaire: str = Field(default="", max_length=1000)


class AvisReponse(BaseModel):
    conversation_id: str
    utile: bool
    commentaire: str
    etat: str
    categorie: str | None
    date: str


class MajTicket(BaseModel):
    """Mise à jour par un technicien : statut (transitions contrôlées), note, assignation
    (nom d'un technicien ; vide : remis dans la file). Au moins un des trois."""

    statut: Statut | None = None
    note: str = Field(default="", max_length=TAILLE_MAX)
    assigne: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def quelque_chose(self) -> MajTicket:
        if self.statut is None and self.assigne is None and not self.note.strip():
            raise ValueError("rien à changer : statut, note ou assigne")
        return self


class CommentaireRequete(BaseModel):
    texte: str = Field(min_length=1, max_length=1000)


class ReouvertureRequete(BaseModel):
    raison: str = Field(min_length=3, max_length=1000,
                        examples=["The VPN drops again since this morning"])


class ConnexionRequete(BaseModel):
    nom: str = Field(min_length=1, max_length=64)
    mot_de_passe: str = Field(min_length=1, max_length=256)


class ConnexionReponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    nom: str
    role: Role
    expire_dans: int  # secondes


class PassageReponse(BaseModel):
    """Passage retrouvé dans la base vectorielle (T23)."""

    id: str  # « GUIDE-VPN#3 » : document et rang du passage
    doc_id: str
    titre: str
    section: str
    categorie: str
    origine: str  # guide ou article
    source: str
    texte: str
    score: float  # similarité cosinus, 0 à 1


class Sante(BaseModel):
    status: str
    modele_charge: bool
    version: str
    llm: bool | None = None  # LLM local actif ? None : détection pas encore terminée


class EtatLLM(BaseModel):
    """LLM local (Ollama) : actif ou non, modèle choisi, et pourquoi."""

    actif: bool
    modele: str
    raison: str
    # réponses écrites par le LLM possibles (LLM actif ET base vectorielle prête) ; sinon
    # l'agent propose les articles validés, et le LLM ne sert qu'aux brouillons de ticket
    reponses: bool = False


class ChangementLLM(BaseModel):
    actif: bool
