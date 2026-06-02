# syntax=docker/dockerfile:1.7
# Multi-stage Python 3.12 image used by api, worker, and beat services.

FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

# System deps for asyncpg/psycopg, pdfplumber, unstructured.
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        libpq-dev \
        poppler-utils \
        tesseract-ocr \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# ---------- Builder ----------
FROM base AS builder

COPY pyproject.toml ./
COPY src ./src
RUN pip install --upgrade pip wheel \
    && pip install --prefix=/install ".[dev]"

# ---------- Runtime ----------
FROM base AS runtime

# Non-root user (SecurityBestPractices §7).
RUN groupadd --system app && useradd --system --gid app --home /app app

COPY --from=builder /install /usr/local
COPY --chown=app:app src /app/src
COPY --chown=app:app alembic /app/alembic
COPY --chown=app:app alembic.ini /app/alembic.ini

ENV PYTHONPATH=/app/src

USER app

EXPOSE 8001

CMD ["uvicorn", "doc_summarizer.main:app", "--host", "0.0.0.0", "--port", "8001"]
