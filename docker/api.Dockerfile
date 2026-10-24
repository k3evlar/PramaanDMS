# Images for the API, the one-shot jobs (migrate, storage-init) and the worker.
# Base image pinned to an exact tag (D67). Both images run as a non-root user (threat T26).
#   target "api"    : API, migrate and storage-init (no OCR libraries)
#   target "worker" : Celery worker with the OCR engines and pinned models (Phase 6, D102)
FROM python:3.12.15-slim-trixie AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv

RUN groupadd --system --gid 10001 pramaan \
 && useradd --system --uid 10001 --gid pramaan --home-dir /srv --shell /usr/sbin/nologin pramaan


FROM base AS worker

# Tesseract 5 with English and orientation (OSD) data, pinned Debian package versions.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      tesseract-ocr=5.5.0-1+b1 tesseract-ocr-eng=1:4.1.0-2 tesseract-ocr-osd=1:4.1.0-2 \
 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements-worker.txt ./
RUN pip install -r requirements-worker.txt

# PP-OCRv5 models, downloaded at build time and checked against pinned SHA-256 (the file
# system is read-only at run time). Done before copying the code so code changes reuse it.
COPY app/legalhash/ocr_models.py /tmp/ocr_models.py
RUN python /tmp/ocr_models.py fetch /opt/ocr-models && chmod -R a+rX /opt/ocr-models && rm /tmp/ocr_models.py
ENV PRAMAAN_OCR_MODEL_DIR=/opt/ocr-models \
    OMP_NUM_THREADS=2

COPY app ./app

ARG BUILD_COMMIT=unknown
ENV PRAMAAN_BUILD_COMMIT=${BUILD_COMMIT}

USER pramaan
CMD ["celery", "-A", "app.worker.celery_app", "worker", "--loglevel=INFO", "--concurrency=2", "--without-gossip", "--without-mingle"]


FROM base AS api

COPY requirements.txt ./
RUN pip install -r requirements.txt

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

ARG BUILD_COMMIT=unknown
ENV PRAMAAN_BUILD_COMMIT=${BUILD_COMMIT}

USER pramaan
EXPOSE 8000

# Default command runs the API; docker-compose.yml overrides it for migrate and storage-init.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
