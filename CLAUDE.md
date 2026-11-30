# Bears

Self-hosted music discovery, download, and library management tool that sits alongside an
existing Navidrome server: ListenBrainz/Deezer discovery, slskd/yt-dlp downloading, import with
metadata matching, a manual tag editor, and an audio trimmer. Brown/yellow bear-with-headphones
theme. No login currently (may add later).

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy (async) + SQLite, Alembic |
| Backend tooling | uv |
| Frontend | React + TypeScript + Vite + Tailwind CSS v4, react-router |
| Frontend tooling | pnpm |
| Background jobs | In-process asyncio worker, persisted in a SQLite `jobs` table — no Redis/Celery |
| Dev environment | Nix flake (`flake.nix`) — `nix develop` provides python/uv/node/pnpm/ffmpeg/chromaprint |
| Deployment | Single Docker image (multi-stage: pnpm builds frontend, then uv/python runtime serves API + static files); Navidrome and slskd run as sibling containers (`docker-compose.yml`) |

## Module boundary rule

`backend/bears/modules/{discovery,downloader,importer,tag_editor,audio_editor}/` each only
import from `bears.core` and themselves — never from each other. Handoffs happen via the
filesystem (import folder) or the shared jobs table, not direct calls. Each module's router is
mounted behind a `BEARS_MODULE_<NAME>_ENABLED` flag so any one can be disabled. Full rule and
rationale: `docs/architecture.md`.

## Navidrome PID rule

Any code that edits tags or moves library files **must** call
`bears.core.pid.check_pid_impact` first and surface the result before committing the change —
this is what stops Bears from silently orphaning a user's Navidrome favorites/playlists.
Full research + sources: `docs/navidrome-pid.md`.

## Running locally

```sh
nix develop
uv sync --dev && uv run alembic upgrade head
uv run uvicorn bears.main:app --reload --app-dir backend --port 8000
# separate terminal:
cd frontend && pnpm install && pnpm dev
```

Full stack as it ships in production:

```sh
cp .env.example .env   # fill in credentials
docker compose up --build
```

## Testing

```sh
uv run pytest
cd frontend && pnpm build   # TS type-check; no frontend test suite yet
```

## Current state / next steps

**Scaffold only — no feature logic implemented yet.** What exists:

- Repo structure, Nix dev shell, backend (FastAPI app factory, `core` kernel, 5 module
  packages each with a real router mounted behind a config flag and a `/status` stub,
  `service.py`/`models.py` placeholders), frontend (shell + nav + one page per module showing
  live backend status), Dockerfile + docker-compose.yml, Alembic migration for `jobs`/
  `settings` tables.
- `bears.core.pid` is the one piece of real business logic already implemented and tested
  (9 passing tests in `backend/bears/tests/core/test_pid.py`) — everything else is a stub.
- Verified working: `uv run pytest`, `docker build` + container boot (serves `/healthz`, the
  built frontend, and all 5 module `/status` endpoints), `pnpm build`, `pnpm dev` with the
  `/api` proxy to a locally-running backend.

**Next step**: pick one module and implement its `service.py` for real — `tag_editor` or
`importer` are the most foundational since `discovery`/`downloader` ultimately feed them.
Start with `importer`: the import-folder watcher + AcoustID/MusicBrainz matching + the
album-fit check, wired through the already-implemented `core.pid` safety check.

**Note for future sessions**: commit after each working increment. This file is the resume
point after a break or a usage-limit cutoff — update the section above as modules get built.
