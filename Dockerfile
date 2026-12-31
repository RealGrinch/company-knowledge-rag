FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    LLM_PROVIDER=extractive \
    EMBEDDING_BACKEND=hash \
    PARSER_BACKEND=builtin \
    DATA_DIR=/app/data/samples \
    STORAGE_DIR=/app/storage

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY data ./data

RUN pip install --upgrade pip \
    && pip install .

RUN mkdir -p /app/storage

EXPOSE 8000

CMD ["company-knowledge-rag", "serve", "--host", "0.0.0.0", "--port", "8000"]
