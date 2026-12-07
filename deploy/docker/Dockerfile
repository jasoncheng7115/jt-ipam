# jt-ipam — optional Docker image (multi-stage).
# Build context MUST be the repo root, e.g.:
#   docker build -f deploy/docker/Dockerfile --target backend .
# This is a SECONDARY deploy path; the primary supported install is systemd + apt
# (scripts/jt-ipam.sh). See deploy/docker/README.md.

# ---------- stage: build the frontend (static dist) ----------
FROM node:22-bookworm-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/pnpm-lock.yaml ./
# pnpm (the version pinned in package.json "packageManager") with the lockfile, as scripts/jt-ipam.sh does;
# npm cannot read the pnpm overrides and would not honour the locked versions
RUN corepack enable && CI=true pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm run build

# ---------- stage: backend (FastAPI / uvicorn + sync + alembic) ----------
FROM python:3.12-slim-bookworm AS backend
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
# no apt / build tools: every dependency ships a prebuilt wheel, and the entrypoint waits for
# PostgreSQL with asyncpg instead of pg_isready. Installing OS packages here would pull whatever
# version the mirror has that day (unpinned build dependencies).
WORKDIR /app
COPY backend/ /app/backend/
RUN pip install --only-binary=:all: ./backend
COPY scripts/ /app/scripts/
COPY deploy/docker/entrypoint-backend.sh /usr/local/bin/entrypoint-backend.sh
RUN chmod +x /usr/local/bin/entrypoint-backend.sh
# run as an unprivileged account like the systemd install (jtipam); it owns only the runtime data dir
# (uploads, audit anchors, GeoIP) — the code under /app stays root-owned and read-only to it
RUN useradd --system --uid 10001 --user-group --home-dir /var/lib/jt-ipam --shell /usr/sbin/nologin jtipam \
    && install -d -o jtipam -g jtipam -m 0750 /var/lib/jt-ipam /var/lib/jt-ipam/uploads
USER jtipam
WORKDIR /app/backend
EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/entrypoint-backend.sh"]
# default command = run the API; the sync service overrides this in compose
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]

# ---------- stage: web (nginx serves the dist + reverse-proxies /api) ----------
# the Debian-based official image already ships openssl (used by the entrypoint for the first-run
# self-signed cert), so nothing is installed on top of it
FROM nginx:stable AS web
COPY --from=frontend /app/frontend/dist /usr/share/nginx/html
COPY deploy/docker/nginx.conf /etc/nginx/conf.d/default.conf
# nginx official image auto-runs scripts in /docker-entrypoint.d/ before starting
COPY deploy/docker/entrypoint-web.sh /docker-entrypoint.d/99-jt-ipam-cert.sh
RUN chmod +x /docker-entrypoint.d/99-jt-ipam-cert.sh
EXPOSE 80 443
