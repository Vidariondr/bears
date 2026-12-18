# Bears

Self-hosted music discovery, download, and library management tool that sits alongside an
existing Navidrome server: ListenBrainz/Deezer discovery, slskd/yt-dlp downloading, import with
metadata matching, a manual tag editor, and an audio trimmer. Look: warm greys with a yellow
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

Agent shells start outside the dev shell, so run tools, including `python3` for one-off scripts, as `nix develop -c <cmd>`. `git commit`
needs no wrapper, because the pre-commit hook re-enters the dev shell itself.

Full stack as it ships in production: README's production section (its folders must exist
before `docker compose up`).

## Testing

```sh
uv run pytest
uv run pytest -m live       # opt-in, never in the hook: real services vs tests/fixtures/http/
ruff check backend && ruff format --check backend   # nixpkgs ruff; `uv run ruff` can't run on NixOS
cd frontend && pnpm lint && pnpm build   # oxlint + TS type-check; no frontend unit tests
scripts/smoke-check         # headless browser check of the built frontend/dist (build first)
```

All of these run on commit via `.githooks/pre-commit` (the smoke check only when something
under `frontend/` or `backend/` is staged); enable it per clone with
`git config core.hooksPath .githooks`. To check finished work, commit it rather than running
the suite first: the hook is the check, and a failing hook leaves nothing committed. The smoke check starts the real app offline with
generated audio and fake Candidate sources, and fails on any console error or a second audio
player. How it works: `backend/bears/tests/smoke/__main__.py`.

**Outbound HTTP**: every client in core gets its httpx client from `bears.core.http`; tests are
offline because the `http_wire` fixture (`tests/http_wire.py`) replaces its transport, and a
request with no reply set fails the test. Parse tests answer with recorded real responses
(`tests/fixtures/http/`, origin in each folder's README).

**Manual testing**: once an issue is committed and the smoke check passed, suggest the user run
`/manual-test`: it starts a throwaway Bears + real Navidrome with seeded music
(`scripts/manual-env`), writes test cases for the issue, and files the user's notes as backlog
issues. After changing `Dockerfile`, `docker-compose.yml` or `docker-entrypoint.sh`, run
`scripts/manual-env check` (the real stack, slow, not in pre-commit).

## Current state / next steps

**`importer` is implemented for real; the other 4 modules are still stubs.**

- Built: the `core` kernel (`docs/architecture.md`) and the `importer` (`docs/importer.md`),
  including cover art (`.scratch/cover-art/issues/`). The frontend has its final look.
- Tried by hand against real downloads/Navidrome: the importer, except cover art, which isn't yet.

**Next step**: continue improving `importer` based on real-world testing, before moving on to
`tag_editor`. The user exercises it by hand (`/manual-test`, or their own Navidrome) and reports back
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
