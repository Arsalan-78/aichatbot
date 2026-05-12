# PDF RAG + FastAPI — bind PORT from cloud (Render/Railway/Fly).
FROM python:3.12-slim-bookworm

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

COPY config.py ai.py ./
COPY rag_chatbot ./rag_chatbot
COPY frontend ./frontend

ENV PYTHONUNBUFFERED=1
ENV SERVE_FRONTEND=true

EXPOSE 8000

CMD ["sh", "-c", "uvicorn rag_chatbot.rag_api:app --host 0.0.0.0 --port ${PORT:-8000}"]
