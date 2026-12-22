# Bears

Self-hosted music discovery, download, and library management tool that sits alongside an
existing Navidrome server: ListenBrainz/Deezer discovery, slskd/yt-dlp downloading, import with
metadata matching, a Library for hand-editing tags, and an audio trimmer. Look: warm greys with a yellow
accent and a bear-mark logo; colors are named tokens in `frontend/src/index.css` (enforced by
the pre-commit hook). No login currently (may add later).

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

`backend/bears/modules/{discovery,downloader,importer,library,audio_editor}/` each only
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

Everything `flake.nix` provides (`python3`, `uv`, `ruff`, `sqlite`, ...) is only on PATH inside
the dev shell, and agent shells start outside it: run them as
`nix develop --quiet --option warn-dirty false -c <cmd>` (to import `bears`: add
`env PYTHONPATH=backend uv run python`). `git commit`
needs no wrapper, because the pre-commit hook re-enters the dev shell itself.

Full stack as it ships in production: README's production section (its folders must exist
before `docker compose up`).

## Testing

```sh
uv run pytest
uv run pytest -m live       # opt-in, never in the hook: real services vs tests/fixtures/http/
ruff check backend && ruff format --check backend   # nixpkgs ruff; `uv run ruff` can't run on NixOS
cd frontend && pnpm lint && pnpm build && pnpm test   # oxlint, TS type-check, Vitest
                            # (pure logic only, next to it as *.test.ts: no DOM, no components)
scripts/smoke-check         # headless browser check of the built frontend/dist (build first)
```

All of these run on commit via `.githooks/pre-commit` (the smoke check only when something
under `frontend/` or `backend/` is staged), and on a merge commit via `.githooks/pre-merge-commit`,
which runs the same script; enable both per clone with
`git config core.hooksPath .githooks`. To check finished work, commit it rather than running
the suite first: the hook is the check, and a failing hook leaves nothing committed. The smoke check starts the real app offline with
generated audio and fake Candidate sources, and fails on any console error or a second audio
player. How it works: `backend/bears/tests/smoke/__main__.py`.

**Outbound HTTP**: `bears.core.http`; faked in tests by `tests/http_wire.py`.

**Manual testing**: once an issue is committed and the smoke check passed, suggest the user run
`/manual-test`: it starts a throwaway Bears + real Navidrome with seeded music
(`scripts/manual-env`), writes test cases for the issue, and files the user's notes as backlog
issues. After changing `Dockerfile`, `docker-compose.yml` or `docker-entrypoint.sh`, run
`scripts/manual-env check` (the real stack, slow, not in pre-commit).

## Current state / next steps

**`importer`, `library` and Discovery slice 1 are implemented for real; downloader and
audio_editor are still stubs.**

- Built: the `core` kernel (`docs/architecture.md`), the `importer` (`docs/importer.md`) with
  cover art, and the Library (spec `.scratch/library/spec.md`, build issues `12`–`33`, plus the
  code review's fixes): album table, track and album edits through the edit engine
  (`core/library_edits/`), Release links and Link all, Gather, Rename artist, Change cover,
  Library Candidates and Download requests (nothing fulfils those yet: no downloader). The
  frontend has its final look.
- Tried by hand against real downloads/Navidrome: the importer, except cover art. The Library
  in one `/manual-test` run (its backlog: issues 34–35).
- Built, not yet tried by hand: Discovery slice 1, ListenBrainz Playlists
  (`.scratch/discovery/spec.md`, issues 01–06, plus the code review's fixes): the home's rows of
  Weekly Exploration / Weekly Jams / Daily Jams kept as history by a daily check, a Playlist
  page with In Library marks, previews (Library file or Deezer clip), delete, Edit rows, and
  picking tracks into Download requests (offered only once something fulfils them). Open
  question for the user: old Playlists stay after a username change. Deezer playlists/m3u and
  charts are later slices, each still to be grilled.

**Next step**: `/manual-test` Discovery slice 1 (needs a real ListenBrainz username with
Playlists). Every `ready-for-agent` backlog issue is built and on `main` (importer
backlog 01, 12, 23, 24, 26, 30, 31, 34, 35, 36; housekeeping 04, 05, 06) and `/manual-test`ed
(2026-12-21: all passed but the "Accept" case, issue 38). Also: `/manual-test` the built
`.scratch/manual-test-no-resets/` spec (one run, no reset), then triage importer backlog 37, 38
and 39 and library-backlog 01–05 (`needs-triage`); importer 02 is `ready-for-human`. The
manual env seeds from real music (spec `.scratch/manual-env-real-music/`, not yet
`/manual-test`ed on the new seed), and a `/manual-test` runs on one `up`: each seed entry a
case changes names it in `changed_by` (`SEED`), and a case needing the fresh seed is marked
`*(first)*`. The Library build's retro tickets
(`.scratch/library-retro/`) are done; the manual env's seed (copies of real tracks from
`test_music/`, `backend/bears/tests/manual_env/seed.py`: every album starred, Backstreet Boys'
*The Hits: Chapter One* Scattered, Adele's *21* linked by its real Release) and `scripts/manual-env star`/`edits` make the
Library's star-landing checks (Edit album, Write Release to files, Rename artist) quick to `/manual-test` again.
Importer feedback from real-world testing (`/manual-test`, or the user's own Navidrome) still
lands in `.scratch/importer-backlog/` and takes priority when the user reports it.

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

### Parallel builds

Before an `/implement-spec` run (orchestrator and each implementer): `docs/agents/implement-spec.md`.
