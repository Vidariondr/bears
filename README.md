# Bears

A self-hosted music discovery, download, and library management tool that sits alongside an
existing [Navidrome](https://www.navidrome.org/) server: 🐻🎧

- **Discovery** — ListenBrainz listening-habit recommendations and Weekly Exploration playlist
  import, plus browsing/pulling Deezer playlists.
- **Downloader** — fetches audio via your own [slskd](https://github.com/slskd/slskd)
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
- Deployment: single Docker image serving the API and the built frontend, run beside your own
  Navidrome and slskd containers (see `docker-compose.yml`)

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
same Navidrome credentials, AcoustID user key and MusicBrainz contact as the Docker stack. Its
Navidrome and slskd addresses are read only as `BEARS_NAVIDROME_URL` (default
`http://navidrome:4533`) and `BEARS_SLSKD_URL` (default none: no Soulseek), e.g.
`BEARS_NAVIDROME_URL=http://localhost:4533` in `.env`.

To run Bears the way it ships in production, `docker-compose.yml` runs Bears alone, next to the
Navidrome and (optionally) slskd you already run yourself: Bears takes their addresses and keys
from `.env` and shares folders with them.

```sh
cp .env.example .env   # fill in NAVIDROME_URL, credentials, and PUID/PGID from `id -u` / `id -g`
mkdir -p data/{import,library,downloads,bears}   # as yourself, not root; or under DATA_DIR
docker compose up --build
```

Bears runs as `PUID:PGID` from `.env`, never as root, and keeps everything in host folders under
`DATA_DIR`; `LIBRARY_DIR` and `DOWNLOADS_DIR` in `.env` point the library and downloads folders at
ones you already have. Create the folders yourself first: Docker would create missing ones owned
by root, which Bears can't write. If you change `PUID` on an existing install, Bears refuses to
start and prints the one command that fixes the ownership.

What your own containers must share with Bears:

- **Navidrome**: its music folder is Bears' library folder (`LIBRARY_DIR`). Bears writes it;
  Navidrome may mount it read-only.
- **slskd** (optional): its downloads folder is Bears' downloads folder (`DOWNLOADS_DIR`), mounted
  **at the same path inside both containers**, `/data/downloads` (in slskd:
  `-v "$DOWNLOADS_DIR:/data/downloads"` and `SLSKD_DOWNLOADS_DIR=/data/downloads`). Bears tells
  slskd which folder under that path to finish each file into; at any other path slskd writes the
  file where Bears never looks, and the finished download never shows up for Bears. Set
  `SLSKD_URL` and `SLSKD_API_KEY` (a key from slskd's `web.authentication.api_keys`). Without
  them Soulseek isn't set up and downloads go to YouTube.
- **The same `PUID:PGID`** for all of them, so each can move or delete what the others wrote.
- **A way to reach them**: a Docker network Bears shares with them (the URL names the container,
  e.g. `http://navidrome:4533`; for slskd inside a VPN container, that container's name), or
  their ports published on the host (`http://host.docker.internal:4533`; the compose maps that
  name to the host). To join an existing network, add to `docker-compose.yml`:

  ```yaml
  services:
    bears:
      networks: [default, media]
  networks:
    media:
      external: true   # the network your Navidrome and slskd are on
  ```

Installs from before this used Docker named volumes (`bears_import_data`, `bears_library_data`,
`bears_bears_state`). To move one over, copy it into the matching folder, e.g.
`docker run --rm -v bears_bears_state:/from -v "$PWD/data/bears:/to" busybox cp -a /from/. /to/`,
then `chown -R` the folders to yourself on the host.

## Testing

```sh
uv run pytest               # offline: every outbound request goes to a test double
uv run pytest -m live       # opt-in: the real services still answer like the recordings
cd frontend && pnpm build   # also catches TS errors; no test suite yet
```

## Project structure

See `docs/architecture.md` for the module layout and boundary rules, and `CLAUDE.md` for the
current state of the project and how to resume work on it.
