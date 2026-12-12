# syntax=docker/dockerfile:1.7
# Image de l'agent : API (uvicorn), interface (Streamlit) et entraînement.
#   docker compose up --build          # voir docker-compose.yml
#
# Construction en deux étapes (T21) :
#   builder : installe les dépendances dans un environnement virtuel, télécharge MiniLM,
#             puis retire ce qui ne sert pas à l'exécution (tests des bibliothèques,
#             en-têtes C, symboles de débogage des bibliothèques compilées, pip) ;
#   runtime : image propre qui ne reçoit que l'environnement prêt, MiniLM et le code.
# Les couches vont de ce qui change le moins (dépendances) à ce qui change le plus (code) :
# modifier le code ne réinstalle rien.

# Vérifié par hadolint dans la CI (T22). Image de base nommée avec sa version exacte dans
# les deux étapes : la même base pour construire et pour exécuter.

# ---------------------------------------------------------------------------------------
FROM python:3.11-slim-bookworm AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    HF_HOME=/opt/huggingface

# binutils (strip) : seulement dans builder, jamais dans l'image finale (version de la
# distribution : l'outil ne part pas dans l'image, l'épingler n'apporterait rien)
# hadolint ignore=DL3008
RUN apt-get update && apt-get install -y --no-install-recommends binutils \
    && rm -rf /var/lib/apt/lists/* \
    && python -m venv /opt/venv

# 1. Dépendances exactes (torch en version CPU). Le cache pip est un montage BuildKit :
#    il accélère les reconstructions sans jamais finir dans l'image.
WORKDIR /build
COPY requirements.lock ./
RUN --mount=type=cache,target=/root/.cache/pip \
    /opt/venv/bin/pip install -r requirements.lock

# 2. MiniLM téléchargé ici : le conteneur démarre ensuite sans internet.
RUN python -c "from sentence_transformers import SentenceTransformer; \
SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device='cpu')"

# 3. Ce qui ne sert qu'à développer ou à compiler : retiré avant la copie vers runtime.
#    Une seule instruction : un fichier supprimé dans une instruction suivante resterait
#    dans la couche précédente. Chaque commande est indépendante (« ; ») : l'échec d'une
#    seule ne saute pas les autres.
RUN set -u; SP=/opt/venv/lib/python3.11/site-packages; \
    find "$SP" -depth -type d \( -name tests -o -name test -o -name __pycache__ \) \
        -exec rm -rf {} +; \
    rm -rf "$SP/torch/include" "$SP/torch/share/cmake"; \
    find /opt/venv -name '*.a' -delete; \
    # jamais les dossiers *.libs : bibliothèques réparées par auditwheel (patchelf), que
    # strip rend illisibles (« ELF load command ... not page-aligned » pour numpy)
    find "$SP" -name '*.so*' -type f -not -path '*.libs/*' \
        -exec strip --strip-unneeded {} + 2>/dev/null; \
    /opt/venv/bin/pip uninstall -y -q pip; \
    python -m compileall -q -j 0 "$SP" > /dev/null; \
    # dernière commande = code de sortie du RUN : une bibliothèque abîmée fait échouer le build
    python -c "import numpy, scipy.sparse, sklearn.svm, pandas, pyarrow, torch, tokenizers, \
transformers, sentence_transformers, streamlit, fastapi, uvicorn; numpy.ones(3) @ numpy.ones(3)"

# ---------------------------------------------------------------------------------------
FROM python:3.11-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH=/opt/venv/bin:$PATH \
    PYTHONPATH=/app \
    HF_HOME=/opt/huggingface \
    HF_HUB_OFFLINE=1 \
    DATA_DIR=/app/data \
    MODELS_DIR=/app/models \
    TICKETS_DIR=/app/tickets

# Utilisateur sans droits root ; il possède seulement les dossiers que l'application écrit
# (les volumes Docker reprennent ces droits). Le pip de l'image de base est retiré : rien
# ne s'installe après la construction. Chaque commande doit réussir (aucune erreur masquée).
# Correctifs de sécurité Debian appliqués à la construction (T22) : l'image de base peut
# avoir des semaines de retard ; Trivy (CI) les signalait (pam, zlib, zstd).
# T23 : la CI donne une valeur nouvelle à chaque construction (numéro du run) : les correctifs
# sont relus à chaque fois, jamais repris d'une couche en cache vieille de plusieurs jours
# (Trivy a trouvé des correctifs util-linux et glibc absents d'une couche en cache).
ARG MAJ_SECURITE=locale
# hadolint ignore=DL3005
RUN echo "correctifs Debian : ${MAJ_SECURITE}" \
    && apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 agent \
    && mkdir -p /app/models /app/tickets /app/data/raw /app/data/processed \
    && chown -R agent:agent /app/models /app/tickets /app/data/raw /app/data/processed \
    && /usr/local/bin/python -m pip uninstall -y -q pip setuptools wheel

WORKDIR /app

# Couches dans l'ordre de stabilité : environnement (~lock), MiniLM, puis le code.
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/huggingface /opt/huggingface
COPY .streamlit ./.streamlit
COPY data/sample ./data/sample
COPY data/eval ./data/eval
# T23 : guides de la base vectorielle (Compose les remplace par un bind mount de ./kb)
COPY kb ./kb
COPY support_agent ./support_agent

USER agent

EXPOSE 8000 8501
# T23 : santé de l'API, vue par `docker ps` et `docker inspect` même sans Compose (docker run).
# Les services qui ne sont pas l'API (ui, train, index) remplacent ou désactivent ce contrôle.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=4)"]
CMD ["python", "-m", "uvicorn", "support_agent.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
