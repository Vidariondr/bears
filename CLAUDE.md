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
ruff check backend          # nixpkgs ruff from the dev shell; `uv run ruff` can't run on NixOS
cd frontend && pnpm lint && pnpm build   # oxlint + TS type-check; no frontend test suite yet
```

All of these run on commit via `.githooks/pre-commit`; enable it per clone with
`git config core.hooksPath .githooks`.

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
- `bears.core.tags` — `TrackTags` (Candidate field names), `read_tags`/`write_tags` (incl.
  MusicBrainz IDs) and `pid_impact`, which feeds real file tags into `core.pid` (this fixed the
  old importer bug where the MBID was never read, so PID verdicts were wrong).
- **`importer` module** (terms in `GLOSSARY.md`; Incoming track states in
  `modules/importer/status.py`):
  - `watcher.py` polls the import folder, creates an Incoming track (`PendingImport` row) per
    settled file + enqueues `importer.match`, marks rows whose file vanished `missing`, ignores
    and purges the rejected area.
  - `matcher.py`: AcoustID → MusicBrainz, iTunes/Deezer text search, filename and tags-only
    fallbacks; records the current matching step (shown while matching). Manual search appends
    to the Candidate list, which is never re-sorted (Accept indexes it by position).
  - Review UI (`/importer`): list + detail, Candidate list with Existing album badge, tag
    comparison, manual edit, cover art, in-browser playback, No match / error states with Retry.
  - Existing album: the Candidate's album folder per the layout template, with its track list
    and a track-number-taken warning (computed at serve time, only for rows awaiting review).
  - Accept: inline "already in your library" warning with the PID verdict (changes / doesn't
    change / unknown); any collision at the target path is a 409 until "Replace anyway"
    (`force`). Writes tags, moves into the library, best-effort Navidrome rescan, records final
    tags + library path. WAV/AIFF can't be accepted (no writable tags): the UI hides Accept, the API returns 422.
  - Reject (awaiting review or error only) moves the file to `<import>/.rejected/`, purged after
    7 days; Undo restores it. Recently handled lists accepts/rejects from the last 7 days.
- Verified: `uv run pytest` (125 tests), `pnpm build`, and by hand in a browser against real
  downloads/Navidrome.

**Next step**: build the one-command "real-life" test environment (`.scratch/importer-backlog/issues/10-real-life-test-environment.md`), then continue improving `importer` based on real-world testing, before moving on to
`tag_editor`. The user exercises it by hand against a real Navidrome instance and reports back
what breaks or feels wrong — treat that feedback as the actual backlog rather than guessing at
polish up front. Known follow-ups live in `.scratch/importer-backlog/`.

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
