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
| `GET /mes-tickets`, `POST /tickets/{id}/commentaires` (T24) | ses tickets | tous |
| `POST /tickets/{id}/rouvrir` (T24 : ticket résolu depuis moins de 7 jours) | ses tickets | 403 |
| `GET /tickets/export.csv` (T24) | 403 | oui |
"""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager, suppress
from dataclasses import asdict
from typing import Annotated, Any

import pandas as pd
from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response, status

from support_agent import __version__
from support_agent.api.schemas import (
    AssistReponse,
    AssistRequete,
    AvisReponse,
    AvisRequete,
    ChangementLLM,
    ChatReponse,
    ChatRequete,
    CommentaireRequete,
    ConnexionReponse,
    ConnexionRequete,
    EtatLLM,
    MajTicket,
    PassageReponse,
    PredictReponse,
    PredictRequete,
    ReouvertureRequete,
    Sante,
    TicketCreation,
    TicketReponse,
)
from support_agent.assistant_fichier import FichierInvalide, lire_csv, traiter
from support_agent.avis import Avis, AvisEmployes
from support_agent.comptes import Comptes
from support_agent.config import CATEGORIES, get_settings
from support_agent.conversation import Action, Conversation, Etat, Extracteur, Modele, Moteur
from support_agent.encodeur import charger_encodeur
from support_agent.extraction import extraire
from support_agent.modele import ModeleSupport
from support_agent.rag.generation import Generateur
from support_agent.rag.index import COMMANDE_INGESTION, IndexIndisponible, IndexVectoriel
from support_agent.rag.llm import ClientOllama, LLMIndisponible
from support_agent.securite import TechnicienDep, Utilisateur, UtilisateurDep, creer_jeton
from support_agent.statistiques import calculer
from support_agent.stockage import Conversations
from support_agent.tickets import ActionRefusee, Statut, Ticket, Tickets, exporter_csv

DELAI_SONDE = 3.0  # secondes : le démarrage n'attend pas un serveur Ollama absent


def sonder_llm() -> tuple[bool, str]:
    """Le LLM local est-il utilisable ? Serveur Ollama joignable ET modèle téléchargé."""
    client = ClientOllama(delai=DELAI_SONDE)
    try:
        etat = client.etat()
    except LLMIndisponible:
        return False, f"Ollama not reachable at {client.url}"
    if not etat["modele_present"]:
        return False, f"model {client.modele} not downloaded (ollama pull {client.modele})"
    return True, f"{client.modele} ready ({client.url})"


class Services:
    """Modèle, conversations et tickets, partagés par l'application.

    Le modèle (torch + MiniLM + base encodée) met ~30 s à charger : il est préchargé en
    arrière-plan au démarrage, sinon au premier appel.
    """

    def __init__(self, modele: Modele | None = None,
                 conversations: Conversations | None = None,
                 tickets: Tickets | None = None, avis: AvisEmployes | None = None,
                 comptes: Comptes | None = None, index: IndexVectoriel | None = None,
                 extracteur: Extracteur | None = None,
                 generateur: Generateur | None = None) -> None:
        self._modele = modele
        self._index = index
        self._extracteur = extracteur
        self._generateur = generateur
        # fournis à la création (tests) : toujours utilisés, LLM actif ou non
        self._fournis = (extracteur is not None, generateur is not None)
        self._llm: bool | None = None  # None : pas encore décidé (OLLAMA_ACTIVE=auto)
        self.llm_raison = ""
        self._verrou_llm = threading.Lock()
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

    @property
    def llm_connu(self) -> bool | None:
        """État du LLM sans le décider (pour /health : ne lance pas la détection)."""
        return self._llm

    @property
    def llm_actif(self) -> bool:
        """LLM local utilisé ? Décidé une fois : OLLAMA_ACTIVE=true / false, ou détection
        (auto) au démarrage ; ensuite, seul un technicien le change (changer_llm)."""
        with self._verrou_llm:
            if self._llm is None:
                choix = get_settings().ollama_active
                if choix == "auto":
                    self._llm, self.llm_raison = sonder_llm()
                else:
                    self._llm = bool(choix)
                    self.llm_raison = f"OLLAMA_ACTIVE={str(self._llm).lower()}"
                etat = "on" if self._llm else "off"
                print(f"LLM local : {etat} ({self.llm_raison})", flush=True)
            return self._llm

    def changer_llm(self, actif: bool) -> None:
        """Bouton de l'application : activer vérifie d'abord le serveur et le modèle (503
        avec la raison sinon) ; désactiver revient aux articles et au brouillon par règles."""
        if actif:
            ok, raison = sonder_llm()
            if not ok:
                raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, raison)
        else:
            raison = "turned off in the application"
        with self._verrou_llm:
            self._llm, self.llm_raison = actif, raison
        print(f"LLM local : {'on' if actif else 'off'} ({raison})", flush=True)

    @property
    def extracteur(self) -> Extracteur | None:
        """T24 : brouillon structuré par le LLM s'il est actif (sinon : règles)."""
        if self._fournis[0]:
            return self._extracteur
        if not self.llm_actif:
            return None
        if self._extracteur is None:
            client = ClientOllama()
            self._extracteur = lambda description: extraire(description, client)
        return self._extracteur

    @property
    def generateur(self) -> Generateur | None:
        """T25 : réponses RAG si le LLM est actif ET la base vectorielle est prête ; sinon
        None (articles, comme en 1.0.0) et on réessaie au message suivant."""
        if self._fournis[1]:
            return self._generateur
        if not self.llm_actif:
            return None
        if self._generateur is None:
            try:
                index = self.index
            except HTTPException:
                return None
            self._generateur = Generateur(index, ClientOllama())
        return self._generateur

    def moteur(self) -> Moteur:
        return Moteur(self.modele, self.tickets, self.extracteur, self.generateur)

    def ticket(self, ident: str, qui: Utilisateur) -> Ticket:
        """Le ticket, si l'utilisateur y a droit (sinon 404, comme pour les conversations)."""
        t = self.tickets.obtenir(ident)
        if t is None or not (qui.technicien or t.auteur == qui.nom):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "ticket inconnu")
        return t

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


def reponse_ticket(t: Ticket) -> TicketReponse:
    return TicketReponse(**t.en_dict(), en_retard=t.en_retard())


def etat_du_llm(s: Services) -> EtatLLM:
    actif = s.llm_actif
    return EtatLLM(actif=actif, modele=get_settings().ollama_modele, raison=s.llm_raison,
                   reponses=actif and s.generateur is not None)


@contextmanager
def refus() -> Iterator[None]:
    """Une règle de gestion refusée (transition, note, délai) devient un 409 explicite."""
    try:
        yield
    except ActionRefusee as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e


def creer_app(modele: Modele | None = None, conversations: Conversations | None = None,
              tickets: Tickets | None = None, avis: AvisEmployes | None = None,
              comptes: Comptes | None = None, index: IndexVectoriel | None = None,
              extracteur: Extracteur | None = None,
              generateur: Generateur | None = None) -> FastAPI:
    svc = Services(modele, conversations, tickets, avis, comptes, index, extracteur, generateur)

    @asynccontextmanager
    async def cycle_de_vie(_: FastAPI) -> AsyncIterator[None]:
        if not svc.modele_charge:
            threading.Thread(target=svc.precharger, daemon=True).start()
        # LLM local décidé tout de suite (détection en arrière-plan si OLLAMA_ACTIVE=auto)
        threading.Thread(target=lambda: svc.llm_actif, daemon=True).start()
        yield

    app = FastAPI(title="Agent_support_info", version=__version__, lifespan=cycle_de_vie,
                  description="Agent de support informatique de premier niveau.")
    app.state.services = svc
    @app.get("/health", response_model=Sante)
    def sante(s: ServicesDep) -> Sante:
        return Sante(status="ok", modele_charge=s.modele_charge, version=__version__,
                     llm=s.llm_connu)

    @app.get("/llm", response_model=EtatLLM)
    def etat_llm(s: ServicesDep, qui: UtilisateurDep) -> EtatLLM:
        """LLM local : actif ou non, et pourquoi (détecté au démarrage ou choisi)."""
        return etat_du_llm(s)

    @app.put("/llm", response_model=EtatLLM)
    def changer_llm(req: ChangementLLM, s: ServicesDep, qui: TechnicienDep) -> EtatLLM:
        """Technicien : active (après vérification du serveur et du modèle) ou désactive le
        LLM local sans redémarrer ; 503 avec la raison si Ollama ou le modèle manque."""
        s.changer_llm(req.actif)
        return etat_du_llm(s)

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
        rep = s.moteur().repondre(conv, req.message, req.action)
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
        rep = s.moteur().repondre(conv, action=Action.CONFIRMER)
        s.conversations.enregistrer(conv)
        assert rep.ticket is not None
        return TicketReponse(**rep.ticket)

    @app.get("/tickets/export.csv")
    def exporter_tickets(s: ServicesDep, qui: TechnicienDep,
                         statut: Statut | None = None) -> Response:
        """T24 : tous les tickets (ou d'un statut) en CSV, pour Excel ou un rapport."""
        contenu = exporter_csv(s.tickets.lister(statut, max(1, len(s.tickets))))
        return Response(contenu, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="tickets.csv"'})

    @app.get("/tickets/{ident}", response_model=TicketReponse)
    def suivre_ticket(ident: str, s: ServicesDep, qui: UtilisateurDep) -> TicketReponse:
        """Suivi d'un ticket par son identifiant (INC-00001) : l'employé ne voit que les
        siens, le technicien les voit tous."""
        return reponse_ticket(s.ticket(ident, qui))

    @app.get("/tickets", response_model=list[TicketReponse])
    def lister_tickets(s: ServicesDep, qui: TechnicienDep, statut: Statut | None = None,
                       limite: Annotated[int, Query(ge=1, le=1000)] = 100,
                       assigne: Annotated[str | None, Query(max_length=64)] = None,
                       non_assignes: bool = False, en_retard: bool | None = None
                       ) -> list[TicketReponse]:
        """Tickets pour les techniciens : cas critiques et priorité haute en tête.
        Filtres T24 : `assigne` (un technicien), `non_assignes`, `en_retard`."""
        qui_assigne = "" if non_assignes else assigne
        return [reponse_ticket(t) for t in s.tickets.lister(
            statut, limite, assigne=qui_assigne, en_retard=en_retard)]

    @app.get("/mes-tickets", response_model=list[TicketReponse])
    def mes_tickets(s: ServicesDep, qui: UtilisateurDep) -> list[TicketReponse]:
        """T24 : les tickets ouverts par l'utilisateur connecté."""
        return [reponse_ticket(t) for t in s.tickets.lister(None, 200, auteur=qui.nom)]

    @app.post("/tickets/{ident}/commentaires", response_model=TicketReponse)
    def commenter_ticket(ident: str, req: CommentaireRequete, s: ServicesDep,
                         qui: UtilisateurDep) -> TicketReponse:
        """T24 : commentaire de l'employé (sur ses tickets) ou d'un technicien."""
        t = s.ticket(ident, qui)
        with refus():
            t2 = s.tickets.commenter(t.id, req.texte, qui.nom)
        assert t2 is not None
        return reponse_ticket(t2)

    @app.post("/tickets/{ident}/rouvrir", response_model=TicketReponse)
    def rouvrir_ticket(ident: str, req: ReouvertureRequete, s: ServicesDep,
                       qui: UtilisateurDep) -> TicketReponse:
        """T24 : l'employé rouvre SON ticket résolu (7 jours au plus), avec une raison.
        Un technicien utilise PATCH (statut en_cours)."""
        t = s.ticket(ident, qui)
        if t.auteur != qui.nom:
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "seul l'auteur rouvre un ticket ; technicien : PATCH")
        with refus():
            t2 = s.tickets.rouvrir(t.id, req.raison, qui.nom)
        assert t2 is not None
        return reponse_ticket(t2)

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
        """Mise à jour par un technicien : assignation, puis statut et note (T24 :
        transitions contrôlées, note obligatoire pour résoudre ou fermer ; 409 sinon)."""
        t = s.tickets.obtenir(ident)
        if t is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "ticket inconnu")
        with refus():
            if req.assigne is not None:
                s.tickets.assigner(t.id, req.assigne, qui.nom)
            if req.statut is not None:
                s.tickets.changer_statut(t.id, req.statut, req.note, qui.nom)
            elif req.note.strip():
                s.tickets.changer_statut(t.id, t.statut, req.note, qui.nom)
        return reponse_ticket(t)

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
