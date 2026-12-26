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
- **Library** — browse the library, move tracks between albums, hand-edit tags/artwork.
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
chromaprint. `scripts/dev` enters it itself, migrates the database and starts the backend
(`uvicorn --reload`) and the frontend dev server together; Ctrl-C stops both:

```sh
scripts/dev                                  # API on :8000, web on http://localhost:5173
scripts/dev --api-port 8001 --web-port 5174  # beside another run
```

It runs against throwaway folders under `.dev-data/` (gitignored; delete it to start over) with
an empty library: the import, library and downloads folders and the database default to the
Docker image's paths (`/data/...`, `/app/state/bears.db`), which a local run can't write.
`BEARS_IMPORT_DIR`, `BEARS_LIBRARY_DIR`, `BEARS_DOWNLOADS_DIR` or `BEARS_DB_PATH` already set in
the environment wins. The frontend dev server proxies `/api/*` to the backend's port.

The backend reads `.env` from the repo root (copy it from `.env.example`), so a local run gets the
same Navidrome credentials, AcoustID key and MusicBrainz contact as the Docker stack. To reach a
Navidrome running outside Compose, also set `BEARS_NAVIDROME_URL` (e.g.
`BEARS_NAVIDROME_URL=http://localhost:4533` in `.env`); its default is Compose's `navidrome` host.

To run the whole stack the way it ships in production (single container, alongside Navidrome
and slskd):

```sh
cp .env.example .env   # fill in credentials, and PUID/PGID from `id -u` / `id -g`
mkdir -p data/{import,library,downloads,bears,navidrome,slskd}   # as yourself, not root; or under DATA_DIR
docker compose up --build
```

Every container runs as `PUID:PGID` from `.env`, never as root, and keeps everything in host
folders under `DATA_DIR` (or edit the library mount to point at your real music folder). Create
those folders yourself first: Docker would create missing ones owned by root, which no container
can write. `downloads` is where Soulseek downloads land, shared by Bears and slskd; Bears moves
each finished one into the import folder. `.env` needs a `SLSKD_API_KEY` (any 16 to 255
characters), which Compose gives to both so Bears can talk to slskd.
If you change `PUID` on an existing install, Bears refuses to start and prints the one command
that fixes the ownership.

Installs from before this used Docker named volumes (`bears_import_data` and so on). To move
one over, copy it into the matching folder, e.g. `docker run --rm -v bears_navidrome_data:/from
-v "$PWD/data/navidrome:/to" busybox cp -a /from/. /to/`, then `chown -R` the folders to
yourself on the host.

## Testing

```sh
uv run pytest               # offline: every outbound request goes to a test double
uv run pytest -m live       # opt-in: the real services still answer like the recordings
cd frontend && pnpm build   # also catches TS errors; no test suite yet
```

## Project structure

See `docs/architecture.md` for the module layout and boundary rules, and `CLAUDE.md` for the
current state of the project and how to resume work on it.
