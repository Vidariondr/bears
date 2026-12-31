# syntax=docker/dockerfile:1

# Pinned images the runtime stage copies tools from, as stages of their own: Dependabot bumps a
# FROM line, never a COPY --from=<image> (checked on its first run, 2026-12-29).
FROM ghcr.io/astral-sh/uv:0.14.0 AS uv
FROM denoland/deno:bin-2.9.10 AS deno

# ---- frontend build stage ----
# Built on the builder's own platform: dist/ is the same static files on every arch, so an arm64
# image doesn't run node under emulation.
FROM --platform=$BUILDPLATFORM node:22-slim AS frontend-build
WORKDIR /app/frontend
RUN corepack enable
COPY frontend/package.json frontend/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
# The build also writes dist/third-party-notices.txt and fails without it.
RUN pnpm build

# ---- python runtime stage ----
FROM python:3.12-slim AS runtime

LABEL org.opencontainers.image.licenses="AGPL-3.0-or-later" \
      org.opencontainers.image.source="https://github.com/Vidariondr/bears"

# ffmpeg: audio_editor trimming. libchromaprint-tools: provides fpcalc for AcoustID lookups.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg \
      libchromaprint-tools \
    && rm -rf /var/lib/apt/lists/*

# uv: pinned (the `uv` stage above), so a rebuild uses the uv the release was built with.
COPY --from=uv /uv /uvx /usr/local/bin/
# deno: the JavaScript runtime yt-dlp (with yt-dlp-ejs) needs to download from YouTube.
COPY --from=deno /deno /usr/local/bin/deno

WORKDIR /app

# Dependency layer first so it's cached across source-only changes.
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/ backend/
# Bears itself, so its version is in the package metadata (`bears.core.version`).
RUN uv sync --frozen --no-dev
COPY alembic.ini docker-entrypoint.sh ./
COPY --from=frontend-build /app/frontend/dist frontend/dist

# Runs as whatever uid/gid docker-compose.yml sets (`user:`), never as root: the folders it
# writes are world-writable with the sticky bit instead of chowned to a baked-in uid.
RUN chmod +x docker-entrypoint.sh \
    && mkdir -p /app/state /data/import /data/library /data/downloads \
    && chmod 1777 /app/state /data/import /data/library /data/downloads

USER 1000:1000

# PYTHONUNBUFFERED: stdout isn't a terminal here, so Python would hold the log back in a buffer
# and `docker logs` would show requests late, or only once the container stops.
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    BEARS_DB_PATH=/app/state/bears.db \
    BEARS_IMPORT_DIR=/data/import \
    BEARS_LIBRARY_DIR=/data/library \
    BEARS_DOWNLOADS_DIR=/data/downloads

# The mounts Bears needs from the host: an import folder, the Navidrome library folder and the
# downloads folder it shares with slskd, plus /app/state for its own data. No VOLUME: Docker
# would give an unmounted folder an anonymous volume, and Bears would start writing the user's
# music into it. The entrypoint's startup check refuses an unmounted /data folder instead
# (/app/state isn't checked: docker-compose.yml mounts it).

# The default BEARS_PORT; the HEALTHCHECK follows the setting.
EXPOSE 4545

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; from bears.config import settings; urllib.request.urlopen(f'http://localhost:{settings.port}/healthz')" || exit 1

ENTRYPOINT ["./docker-entrypoint.sh"]
