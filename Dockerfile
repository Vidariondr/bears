# syntax=docker/dockerfile:1

# ---- frontend build stage ----
FROM node:22-slim AS frontend-build
WORKDIR /app/frontend
RUN corepack enable
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# ---- python runtime stage ----
FROM python:3.12-slim AS runtime

# ffmpeg: audio_editor trimming. libchromaprint-tools: provides fpcalc for AcoustID lookups.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg \
      libchromaprint-tools \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

WORKDIR /app

# Dependency layer first so it's cached across source-only changes.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev

COPY backend/ backend/
COPY alembic.ini docker-entrypoint.sh ./
COPY --from=frontend-build /app/frontend/dist frontend/dist

RUN chmod +x docker-entrypoint.sh \
    && useradd --create-home --uid 1000 bears \
    && mkdir -p /app/state /data/import /data/library \
    && chown -R bears:bears /app /data

USER bears

ENV PATH="/app/.venv/bin:$PATH" \
    BEARS_DB_PATH=/app/state/bears.db \
    BEARS_IMPORT_DIR=/data/import \
    BEARS_LIBRARY_DIR=/data/library

# The two mounts Bears actually needs from the host: an import folder and the Navidrome
# library folder. Internal app state (/app/state) is not meant to be user-managed.
VOLUME ["/data/import", "/data/library"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz')" || exit 1

ENTRYPOINT ["./docker-entrypoint.sh"]
