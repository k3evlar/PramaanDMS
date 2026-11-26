# LOCAL TEST time-stamp authority (Phase 19, D64): a Python standard-library server that calls
# `openssl ts -reply`. Not a trusted authority. Same pinned base as the app images (D67).
FROM python:3.12.15-slim-trixie

RUN groupadd --system --gid 10001 pramaan \
 && useradd --system --uid 10001 --gid pramaan --home-dir /srv --shell /usr/sbin/nologin pramaan
WORKDIR /srv
COPY docker/tsa/server.py ./server.py
USER pramaan
EXPOSE 3161
CMD ["python", "/srv/server.py"]
