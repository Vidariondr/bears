# Bears

A self-hosted music discovery, download, and library management tool that sits alongside an
existing [Navidrome](https://www.navidrome.org/) server: 🐻🎧

- **Discovery** — ListenBrainz listening-habit recommendations and Weekly Exploration playlist
  import, plus browsing/pulling Deezer playlists.
- **Downloader** — fetches audio via a sibling [slskd](https://github.com/slskd/slskd)
  (Soulseek) container or bundled yt-dlp.
- **Importer** — watches an import folder, matches files against AcoustID/MusicBrainz/
  iTunes/Deezer, checks whether a track fits an existing album, and waits for you to accept
  the proposed tags.
- **Tag editor** — browse the library, move tracks between albums, hand-edit tags/artwork.
- **Audio editor** — trim excess out of a track with ffmpeg.

Every module works independently (see `docs/architecture.md`) and is careful not to change a
track's Navidrome Persistent ID without warning you first (see `docs/navidrome-pid.md`).

## Stack

- Backend: Python 3.12, FastAPI, SQLAlchemy (async) + SQLite, Alembic, [uv](https://docs.astral.sh/uv/)
- Frontend: React + TypeScript + Vite + Tailwind CSS, [pnpm](https://pnpm.io/)
- Background jobs: in-process asyncio worker, persisted in a SQLite `jobs` table (no Redis/Celery)
- Deployment: single Docker image serving the API and the built frontend; Navidrome and slskd
  run as sibling containers (see `docker-compose.yml`)

## Running locally

This repo ships a Nix flake (`flake.nix`) that provides Python, uv, Node, pnpm, ffmpeg, and
chromaprint — enter it with `nix develop` before running anything below. (If you're not on
Nix, install those tools yourself and skip straight to the commands.)

```sh
nix develop

# backend
uv sync --dev
uv run alembic upgrade head
uv run uvicorn bears.main:app --reload --app-dir backend --port 8000

# frontend (separate terminal)
cd frontend
pnpm install
pnpm dev
```

The frontend dev server proxies `/api/*` to `localhost:8000`.

To run the whole stack the way it ships in production (single container, alongside Navidrome
and slskd):

```sh
cp .env.example .env   # fill in credentials
docker compose up --build
```

## Testing

```sh
uv run pytest
cd frontend && pnpm build   # also catches TS errors; no test suite yet
```

## Project structure

See `docs/architecture.md` for the module layout and boundary rules, and `CLAUDE.md` for the
current state of the project and how to resume work on it.
