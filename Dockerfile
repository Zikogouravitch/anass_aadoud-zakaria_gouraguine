# Image unique de l'agent : API (uvicorn), interface (Streamlit) et entraînement.
#   docker compose up --build          # voir docker-compose.yml
FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app \
    HF_HOME=/opt/huggingface \
    DATA_DIR=/app/data \
    MODELS_DIR=/app/models \
    TICKETS_DIR=/app/tickets

WORKDIR /app

# 1. Dépendances exactes (torch en version CPU) : couche gardée en cache tant que le
#    lock ne change pas.
COPY requirements.lock ./
RUN pip install -r requirements.lock

# 2. MiniLM téléchargé à la construction : le conteneur démarre ensuite sans internet.
RUN python -c "from sentence_transformers import SentenceTransformer; \
SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device='cpu')"
ENV HF_HUB_OFFLINE=1

# 3. Code et données versionnées (base de connaissances, jeux d'évaluation).
COPY support_agent ./support_agent
COPY .streamlit ./.streamlit
COPY data/sample ./data/sample
COPY data/eval ./data/eval

# 4. Utilisateur sans droits root ; il possède seulement les dossiers que l'application
#    écrit (les volumes Docker reprennent ces droits).
RUN useradd --create-home --uid 1000 agent \
    && mkdir -p models tickets data/raw data/processed \
    && chown -R agent:agent models tickets data/raw data/processed
USER agent

EXPOSE 8000 8501
CMD ["python", "-m", "uvicorn", "support_agent.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
