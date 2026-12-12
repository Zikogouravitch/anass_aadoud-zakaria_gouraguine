"""Recherche augmentée (T23) : documents, découpage, base vectorielle ChromaDB, client Ollama.

    documents.py   guides Markdown de kb/ et articles de la base de connaissances
    decoupage.py   découpage en passages (chunking) par section, avec chevauchement
    index.py       base vectorielle ChromaDB (serveur Docker ou dossier local)
    contexte.py    récupération du contexte d'une question (similarité, filtres, budget)
    ingestion.py   commande : documents → passages → vecteurs MiniLM → ChromaDB
    recherche.py   commande : les passages les plus proches d'une question
    llm.py         client Ollama (sortie libre ou structurée par un schéma JSON)
"""
