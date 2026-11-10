# Eval image for the TLSH and reference-ssdeep baselines (Phase 11, D122). Not part of the app:
# it is never started by `docker compose up`, holds no secrets and opens no ports.
# py-tlsh only comes as source, so the build stage compiles it; the run stage keeps only the
# built wheels and the ssdeep runtime library. Base image pinned to an exact tag (D67).
FROM python:3.12.15-slim-trixie AS build

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential libfuzzy-dev \
 && rm -rf /var/lib/apt/lists/*
COPY ml/requirements-eval-tlsh.txt /tmp/req.txt
# setuptools 80.10.2: python-ssdeep 3.4 still imports pkg_resources, which setuptools 81 removed.
# Build stage only; the run stage has no setuptools pin of its own.
RUN pip install setuptools==80.10.2 wheel==0.48.0 cffi==2.1.1 pycparser==3.12 \
 && pip wheel --no-build-isolation --no-deps -r /tmp/req.txt -w /wheels


FROM python:3.12.15-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update \
 && apt-get install -y --no-install-recommends libfuzzy2 \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 pramaan \
 && useradd --system --uid 10001 --gid pramaan --home-dir /repo --shell /usr/sbin/nologin pramaan
COPY --from=build /wheels /wheels
RUN pip install --no-index --find-links /wheels py-tlsh==5.0.0 ppdeep==20260221 ssdeep==3.4 cffi==2.1.1 pycparser==3.12 six==1.17.0 \
 && rm -rf /wheels

# The repository (code, dataset, stored OCR) is mounted read-only at /repo; only the scores
# folder is writable (docker/compose.eval.yml).
WORKDIR /repo
USER pramaan
ENTRYPOINT ["python", "-m", "ml.eval.baselines.run"]
