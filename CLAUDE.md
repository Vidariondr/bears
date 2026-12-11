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

**`importer` is implemented for real; the other 4 modules are still stubs.**

- Scaffold: repo structure, Nix dev shell, FastAPI app factory, `core` kernel, 5 module
  packages, frontend shell, Dockerfile + docker-compose.yml.
- `bears.core.pid` — PID expression parser + impact checker.
- Cross-cutting settings layer (`bears.core.settings_store` / `settings_router.py`, mounted
  unconditionally, not behind a module flag) — `GET/PUT /api/settings`. One setting so far:
  `library.layout_template`.
- `bears.core.library_layout.render_library_path` — renders a library file path from that
  template + tags, with path-escape sanitization.
- **`importer` module, fully implemented**: `watcher.py` polls the import folder and creates a
  `PendingImport` row + enqueues an `importer.match` job per new settled file, and reconciles
  rows whose source file disappeared to `"missing"`. `matcher.py` fingerprints via AcoustID →
  MusicBrainz, supplements with iTunes/Deezer text search (with cover art), falls back to a
  filename-parsed candidate, and finally a tags-only candidate, checking album-fit against the
  library folder directly. `service.py` handles accept/reject — `accept` uses
  `core.pid.check_pid_impact` on re-import collisions, writes tags (including
  `musicbrainz_trackid`/`albumid`, with TXXX/freeform-atom registration for MP3/M4A), triggers a
  best-effort Navidrome rescan, and moves the file into the library (with an `EXDEV` copy+delete
  fallback for cross-volume moves in Docker). Frontend has a review page (`/importer` — tag
  comparison, cover art, candidate picker, manual tag-edit overrides, on-demand manual search
  against iTunes/Deezer/MusicBrainz, manual rescan button) and a Settings page (`/settings`,
  outside the module nav since it's cross-cutting). Manual search (`matcher.search_*_candidates`
  + `matcher.dedupe_merge`, `POST /api/importer/pending/{id}/search`) appends results to a
  row's existing candidates without ever re-sorting them, since `accept` indexes into that list
  by raw position.
- Verified working end-to-end: `uv run pytest` (51 tests), `pnpm build`, and manual runs against
  real downloads/metadata/Navidrome. Known pre-existing limitation: WAVE/AIFF get no easy tag
  wrapper from mutagen regardless of field.

**Next step**: continue improving `importer` based on real-world testing, before moving on to
`tag_editor`. The user exercises it by hand against a real Navidrome instance and reports back
what breaks or feels wrong — treat that feedback as the actual backlog rather than guessing at
polish up front.

`tag_editor` is the module after that — it's the more central consumer of
`core.pid.check_pid_impact`, since moving an existing library track is exactly the
retag-or-move-not-both scenario `docs/navidrome-pid.md` warns about — but don't start it until
the importer round of fixes is done.

**Note for future sessions**: commit after each working increment. This file is the resume
point after a break or a usage-limit cutoff — update the section above as modules get built,
but keep it a snapshot of current state, not a changelog (git history already has that).

## Agent skills

### Issue tracker

Issues are local markdown files under `.scratch/<feature>/` (no remote tracker). See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`, recorded as a `Status:` line in each issue file. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: one `GLOSSARY.md` and `docs/adr/` at the repo root, created lazily. See `docs/agents/domain.md`.
