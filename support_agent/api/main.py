"""Application FastAPI.

    uvicorn support_agent.api.main:app --reload      # http://localhost:8000/docs

Authentification (T15) : `POST /login` donne un jeton JWT, à envoyer ensuite dans l'en-tête
`Authorization: Bearer <jeton>`. Seuls `/health` et `/login` sont ouverts.

| Route | Employé | Technicien |
| --- | --- | --- |
| `/predict`, `/chat`, `POST /tickets`, `/feedback` | ses conversations | toutes |
| `GET /tickets/{id}` | ses tickets | tous |
| `GET /tickets`, `PATCH /tickets/{id}`, `/assist`, `/stats` | 403 | oui |
| `GET /kb/recherche` (T23 : passages de la base vectorielle) | oui | oui |
"""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict
from typing import Annotated, Any

import pandas as pd
from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, status

from support_agent import __version__
from support_agent.api.schemas import (
    AssistReponse,
    AssistRequete,
    AvisReponse,
    AvisRequete,
    ChatReponse,
    ChatRequete,
    ConnexionReponse,
    ConnexionRequete,
    MajTicket,
    PassageReponse,
    PredictReponse,
    PredictRequete,
    Sante,
    TicketCreation,
    TicketReponse,
)
from support_agent.assistant_fichier import FichierInvalide, lire_csv, traiter
from support_agent.avis import Avis, AvisEmployes
from support_agent.comptes import Comptes
from support_agent.config import CATEGORIES, get_settings
from support_agent.conversation import Action, Conversation, Etat, Modele, Moteur
from support_agent.encodeur import charger_encodeur
from support_agent.modele import ModeleSupport
from support_agent.rag.index import COMMANDE_INGESTION, IndexIndisponible, IndexVectoriel
from support_agent.securite import TechnicienDep, Utilisateur, UtilisateurDep, creer_jeton
from support_agent.statistiques import calculer
from support_agent.stockage import Conversations
from support_agent.tickets import Statut, Tickets


class Services:
    """Modèle, conversations et tickets, partagés par l'application.

    Le modèle (torch + MiniLM + base encodée) met ~30 s à charger : il est préchargé en
    arrière-plan au démarrage, sinon au premier appel.
    """

    def __init__(self, modele: Modele | None = None,
                 conversations: Conversations | None = None,
                 tickets: Tickets | None = None, avis: AvisEmployes | None = None,
                 comptes: Comptes | None = None, index: IndexVectoriel | None = None) -> None:
        self._modele = modele
        self._index = index
        self._verrou = threading.Lock()
        self._verrou_index = threading.Lock()
        self.conversations = conversations if conversations is not None else Conversations()
        self.tickets = tickets if tickets is not None else Tickets()
        self.avis = avis if avis is not None else AvisEmployes()
        self.comptes = comptes if comptes is not None else Comptes()

    @property
    def modele_charge(self) -> bool:
        return self._modele is not None

    @property
    def modele(self) -> Modele:
        with self._verrou:
            if self._modele is None:
                try:
                    m = ModeleSupport.charger()
                except FileNotFoundError as e:
                    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
                m.hyper = type(m.hyper)(**{**m.hyper.__dict__,
                                           "seuil": get_settings().seuil_abstention})
                m.predire("warm up: my VPN does not connect")  # charge MiniLM et la base
                self._modele = m
            return self._modele

    @property
    def index(self) -> IndexVectoriel:
        """Base vectorielle (T23), ouverte au premier appel. Absente ou injoignable : 503 avec
        la commande à lancer ; on réessaie à l'appel suivant (le serveur peut démarrer après)."""
        with self._verrou_index:
            if self._index is None:
                encodeur = getattr(self._modele, "encodeur", None) or charger_encodeur()
                try:
                    index = IndexVectoriel.ouvrir(encodeur)
                except IndexIndisponible as e:
                    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
                if len(index) == 0:
                    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                                        f"base vectorielle vide : lancer {COMMANDE_INGESTION}")
                self._index = index
            return self._index

    def precharger(self) -> None:
        # modèle absent : on ne bloque pas le démarrage, l'erreur 503 sera renvoyée à l'appel
        with suppress(HTTPException):
            _ = self.modele

    def conversation(self, ident: str, qui: Utilisateur) -> Conversation:
        """La conversation, si l'utilisateur y a droit (sinon 404 : on ne révèle pas
        l'existence des conversations des autres)."""
        conv = self.conversations.obtenir(ident)
        if conv is None or not (qui.technicien or conv.auteur == qui.nom):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "conversation inconnue")
        return conv


def services(request: Request) -> Services:
    s: Services = request.app.state.services
    return s


ServicesDep = Annotated[Services, Depends(services)]


def creer_app(modele: Modele | None = None, conversations: Conversations | None = None,
              tickets: Tickets | None = None, avis: AvisEmployes | None = None,
              comptes: Comptes | None = None, index: IndexVectoriel | None = None) -> FastAPI:
    svc = Services(modele, conversations, tickets, avis, comptes, index)

    @asynccontextmanager
    async def cycle_de_vie(_: FastAPI) -> AsyncIterator[None]:
        if not svc.modele_charge:
            threading.Thread(target=svc.precharger, daemon=True).start()
        yield

    app = FastAPI(title="Agent_support_info", version=__version__, lifespan=cycle_de_vie,
                  description="Agent de support informatique de premier niveau.")
    app.state.services = svc
    @app.get("/health", response_model=Sante)
    def sante(s: ServicesDep) -> Sante:
        return Sante(status="ok", modele_charge=s.modele_charge, version=__version__)

    @app.post("/login", response_model=ConnexionReponse)
    def connexion(req: ConnexionRequete, s: ServicesDep) -> ConnexionReponse:
        """Nom et mot de passe → jeton JWT. Le message d'échec est le même, que le nom
        existe ou non."""
        compte = s.comptes.authentifier(req.nom, req.mot_de_passe)
        if compte is None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "nom ou mot de passe incorrect",
                                headers={"WWW-Authenticate": "Bearer"})
        jeton, duree = creer_jeton(compte.nom, compte.role)
        return ConnexionReponse(access_token=jeton, role=compte.role, nom=compte.nom,
                                expire_dans=duree)

    @app.post("/predict", response_model=PredictReponse)
    def predire(req: PredictRequete, s: ServicesDep, qui: UtilisateurDep) -> PredictReponse:
        """Classement seul d'un message (sans conversation)."""
        return PredictReponse(**s.modele.predire(req.text).en_dict())

    @app.post("/chat", response_model=ChatReponse)
    def chat(req: ChatRequete, s: ServicesDep, qui: UtilisateurDep) -> ChatReponse:
        """Un tour de conversation : un message libre ou une action (resolu, non_resolu,
        technicien, confirmer_ticket, annuler)."""
        if req.conversation_id is None:
            conv = s.conversations.nouvelle()
            conv.auteur = qui.nom
        else:
            conv = s.conversation(req.conversation_id, qui)
        rep = Moteur(s.modele, s.tickets).repondre(conv, req.message, req.action)
        s.conversations.enregistrer(conv)
        return ChatReponse(**asdict(rep))

    @app.post("/tickets", response_model=TicketReponse, status_code=status.HTTP_201_CREATED)
    def creer_ticket(req: TicketCreation, s: ServicesDep, qui: UtilisateurDep) -> TicketReponse:
        """Crée le ticket pré-rempli d'une conversation, après confirmation de l'employé.

        Seule une conversation dont l'escalade a été proposée peut produire un ticket ;
        un second appel renvoie le même ticket (pas de doublon)."""
        conv = s.conversation(req.conversation_id, qui)
        if conv.etat not in {Etat.ESCALADE_PROPOSEE, Etat.TICKET_CREE}:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"aucune escalade proposée dans cette conversation "
                                f"(état : {conv.etat})")
        rep = Moteur(s.modele, s.tickets).repondre(conv, action=Action.CONFIRMER)
        s.conversations.enregistrer(conv)
        assert rep.ticket is not None
        return TicketReponse(**rep.ticket)

    @app.get("/tickets/{ident}", response_model=TicketReponse)
    def suivre_ticket(ident: str, s: ServicesDep, qui: UtilisateurDep) -> TicketReponse:
        """Suivi d'un ticket par son identifiant (INC-00001) : l'employé ne voit que les
        siens, le technicien les voit tous."""
        t = s.tickets.obtenir(ident)
        if t is None or not (qui.technicien or t.auteur == qui.nom):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "ticket inconnu")
        return TicketReponse(**t.en_dict())

    @app.get("/tickets", response_model=list[TicketReponse])
    def lister_tickets(s: ServicesDep, qui: TechnicienDep, statut: Statut | None = None,
                       limite: Annotated[int, Query(ge=1, le=1000)] = 100
                       ) -> list[TicketReponse]:
        """Tickets pour les techniciens : cas critiques et priorité haute en tête."""
        return [TicketReponse(**t.en_dict()) for t in s.tickets.lister(statut, limite)]

    @app.post("/assist", response_model=AssistReponse)
    def assister(req: AssistRequete, s: ServicesDep, qui: TechnicienDep) -> AssistReponse:
        """Classe un lot de messages et le trie pour le technicien, cas critiques en tête."""
        df = pd.DataFrame({"ligne": range(1, len(req.textes) + 1),
                           "text": [" ".join(t.split()) for t in req.textes]})
        df = df[df["text"] != ""]
        return AssistReponse(**traiter(s.modele, df))

    @app.post("/assist/csv", response_model=AssistReponse)
    def assister_csv(s: ServicesDep, qui: TechnicienDep, contenu: Annotated[bytes, Body(
            media_type="text/csv", description="Fichier CSV de tickets (2 Mo, 2000 lignes)")],
                     ) -> AssistReponse:
        """Même traitement pour un fichier CSV envoyé tel quel (Content-Type: text/csv)."""
        try:
            df = lire_csv(contenu)
        except FichierInvalide as e:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(e)) from e
        return AssistReponse(**traiter(s.modele, df))

    @app.post("/feedback", response_model=AvisReponse, status_code=status.HTTP_201_CREATED)
    def donner_avis(req: AvisRequete, s: ServicesDep, qui: UtilisateurDep) -> AvisReponse:
        """Avis de l'employé sur l'aide reçue ; un nouvel avis remplace le précédent."""
        conv = s.conversation(req.conversation_id, qui)
        if conv.etat == Etat.NOUVELLE:
            raise HTTPException(status.HTTP_409_CONFLICT, "aucune aide donnée dans cette "
                                                          "conversation")
        a = s.avis.ajouter(Avis(conv.id, req.utile, req.commentaire.strip(), str(conv.etat),
                                (conv.prediction or {}).get("categorie")))
        return AvisReponse(**a.en_dict())

    @app.get("/stats")
    def statistiques(s: ServicesDep, qui: TechnicienDep) -> dict[str, Any]:
        """Incidents par catégorie, taux de résolution, tickets (catégorie, priorité,
        statut, groupe) et avis des employés."""
        return calculer(s.conversations.toutes(), s.tickets.lister(None, max(1, len(s.tickets))),
                        s.avis.tous())

    @app.patch("/tickets/{ident}", response_model=TicketReponse)
    def maj_ticket(ident: str, req: MajTicket, s: ServicesDep, qui: TechnicienDep
                   ) -> TicketReponse:
        """Mise à jour par un technicien : statut et note."""
        t = s.tickets.changer_statut(ident.strip().upper(), req.statut, req.note)
        if t is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "ticket inconnu")
        return TicketReponse(**t.en_dict())

    @app.get("/kb/recherche", response_model=list[PassageReponse])
    def rechercher_kb(s: ServicesDep, qui: UtilisateurDep,
                      q: Annotated[str, Query(min_length=2, max_length=500)],
                      k: Annotated[int, Query(ge=1, le=10)] = 4,
                      categorie: str | None = None) -> list[PassageReponse]:
        """Recherche par similarité dans la base vectorielle ChromaDB (guides et articles) :
        les `k` passages les plus proches de `q`, éventuellement d'une seule catégorie."""
        if categorie is not None and categorie not in CATEGORIES:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                f"catégorie inconnue : {categorie}")
        try:
            trouves = s.index.chercher(" ".join(q.split()), k=k, categorie=categorie)
        except IndexIndisponible as e:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(e)) from e
        return [PassageReponse(**asdict(t)) for t in trouves]

    return app


app = creer_app()
