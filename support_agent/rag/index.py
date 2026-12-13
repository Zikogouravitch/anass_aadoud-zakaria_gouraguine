"""Base vectorielle ChromaDB des passages de la base de connaissances.

Deux façons de l'ouvrir, choisies par CHROMA_URL :

- vide (poste, tests, CI) : base locale dans le dossier CHROMA (data/chroma, hors Git) ;
- http://chroma:8000 (Docker Compose, profil « rag ») : serveur ChromaDB dans son conteneur,
  volume « chroma », joignable seulement sur le réseau interne « back ».

Les vecteurs sont calculés par NOTRE encodeur (MiniLM, normalisés) et donnés à Chroma :
la collection n'a pas de fonction d'embedding propre, donc rien n'est téléchargé et la
question est encodée exactement comme les passages. Distance cosinus : score = 1 - distance.

chromadb est importé à l'ouverture seulement : sans lui (exécutable Windows), le reste de
l'application marche et `IndexIndisponible` explique pourquoi la recherche manque.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import numpy as np

from support_agent.config import CHROMA, get_settings
from support_agent.encodeur import Encodeur
from support_agent.rag.decoupage import Passage

COLLECTION = "base_connaissances"  # 3 caractères au moins (règle de Chroma)
LOT = 256  # passages envoyés à Chroma par appel


class IndexIndisponible(RuntimeError):
    """Base vectorielle absente, vide ou injoignable (avec la commande qui la construit)."""


COMMANDE_INGESTION = "python -m support_agent.rag.ingestion"


@dataclass(frozen=True)
class Trouve:
    """Un passage retrouvé, avec sa similarité cosinus à la question (0 à 1)."""

    id: str
    doc_id: str
    titre: str
    section: str
    categorie: str
    origine: str
    source: str
    texte: str
    score: float


def ouvrir_client(url: str | None = None, dossier: Path | None = None) -> Any:
    """Client ChromaDB : HTTP si une adresse est donnée (ou CHROMA_URL), sinon local."""
    try:
        import chromadb
        from chromadb.config import Settings as ReglagesChroma
    except ImportError as e:  # exécutable Windows : chromadb n'est pas livré
        raise IndexIndisponible("chromadb n'est pas installé : recherche vectorielle "
                                "indisponible") from e
    reglages = ReglagesChroma(anonymized_telemetry=False)  # aucune donnée envoyée à Chroma
    url = get_settings().chroma_url if url is None else url
    if url:
        adresse = urlparse(url)
        try:
            return chromadb.HttpClient(host=adresse.hostname or "localhost",
                                       port=adresse.port or 8000,
                                       ssl=adresse.scheme == "https", settings=reglages)
        except Exception as e:  # serveur arrêté ou injoignable
            raise IndexIndisponible(f"serveur ChromaDB injoignable ({url}) : {e}") from e
    dossier = CHROMA if dossier is None else dossier
    dossier.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(dossier), settings=reglages)


class IndexVectoriel:
    def __init__(self, client: Any, encodeur: Encodeur, nom: str = COLLECTION) -> None:
        self._client = client
        self._encodeur = encodeur
        self.nom = nom
        self._collection = client.get_or_create_collection(
            nom, embedding_function=None, configuration={"hnsw": {"space": "cosine"}})

    @classmethod
    def ouvrir(cls, encodeur: Encodeur, url: str | None = None, dossier: Path | None = None,
               nom: str = COLLECTION) -> IndexVectoriel:
        return cls(ouvrir_client(url, dossier), encodeur, nom)

    def __len__(self) -> int:
        return int(self._collection.count())

    def remplacer(self, passages: list[Passage]) -> dict[str, int]:
        """Met la collection exactement à jour : ajoute ou remplace les passages donnés,
        retire ceux qui n'existent plus (document supprimé ou raccourci)."""
        ids = [p.id for p in passages]
        if len(set(ids)) != len(ids):
            raise ValueError("identifiants de passages en double")
        anciens = set(self._collection.get(include=[])["ids"])
        retires = sorted(anciens - set(ids))
        for i in range(0, len(retires), LOT):
            self._collection.delete(ids=retires[i:i + LOT])
        for i in range(0, len(passages), LOT):
            lot = passages[i:i + LOT]
            vecteurs = self._encodeur.encode([p.a_encoder for p in lot])
            self._collection.upsert(ids=[p.id for p in lot],
                                    embeddings=np.asarray(vecteurs, dtype=np.float32),
                                    documents=[p.texte for p in lot],
                                    metadatas=[p.metadonnees() for p in lot])
        return {"passages": len(passages), "ajoutes": len(set(ids) - anciens),
                "retires": len(retires)}

    def textes(self) -> list[str]:
        """Tous les passages de la base (pour la liste des adresses autorisées, T26)."""
        return [str(d) for d in self._collection.get(include=["documents"])["documents"]]

    def section(self, doc_id: str, section: str) -> list[Trouve]:
        """Passages d'une section d'un document, dans l'ordre (score 1 : choisis, pas
        trouvés par similarité)."""
        r = self._collection.get(where={"$and": [{"doc_id": doc_id}, {"section": section}]},
                                 include=["documents", "metadatas"])
        trouves = [Trouve(ident, str(m["doc_id"]), str(m["titre"]), str(m["section"]),
                          str(m["categorie"]), str(m["origine"]), str(m.get("source", "")),
                          doc, 1.0)
                   for ident, doc, m in zip(r["ids"], r["documents"], r["metadatas"],
                                            strict=True)]
        return sorted(trouves, key=lambda t: int(t.id.rsplit("#", 1)[1]))

    def chercher(self, texte: str, k: int = 4, categorie: str | None = None,
                 vecteur: np.ndarray | None = None) -> list[Trouve]:
        """Les `k` passages les plus proches (similarité cosinus), éventuellement d'une
        seule catégorie."""
        if len(self) == 0:
            raise IndexIndisponible(f"base vectorielle vide : lancer {COMMANDE_INGESTION}")
        q = vecteur if vecteur is not None else self._encodeur.encode([texte])[0]
        r = self._collection.query(
            query_embeddings=[np.asarray(q, dtype=np.float32)], n_results=k,
            where={"categorie": categorie} if categorie else None,
            include=["documents", "metadatas", "distances"])
        return [Trouve(ident, str(m["doc_id"]), str(m["titre"]), str(m["section"]),
                       str(m["categorie"]), str(m["origine"]), str(m.get("source", "")),
                       doc, round(1.0 - float(d), 3))
                for ident, doc, m, d in zip(r["ids"][0], r["documents"][0],
                                            r["metadatas"][0], r["distances"][0], strict=True)]
