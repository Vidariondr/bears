# Bears

Self-hosted music discovery, download, and library management tool that sits alongside an
existing Navidrome server: ListenBrainz/Deezer discovery, slskd/yt-dlp downloading, import with
metadata matching, a Library for hand-editing tags, and an audio trimmer. Look: warm greys with
a yellow accent and a bear-mark logo; colors are named tokens in `frontend/src/index.css`. No
login.

Backend: Python 3.12, FastAPI, async SQLAlchemy + SQLite, Alembic, uv. Frontend: React +
TypeScript + Vite + Tailwind v4, pnpm. Background jobs: an in-process asyncio worker over a
SQLite `jobs` table. Ships as one Docker image beside Navidrome and slskd (`docker-compose.yml`).

## Module boundary rule

`backend/bears/modules/{discovery,downloader,importer,library,audio_editor}/` each only
import from `bears.core` and themselves. Handoffs go through the filesystem (import folder) or
the jobs table. Each module's router sits behind a `BEARS_MODULE_<NAME>_ENABLED` flag. Full rule
and rationale: `docs/architecture.md`.

## Navidrome PID rule

Any code that edits tags or moves library files **must** call
`bears.core.pid.check_pid_impact` first and surface the result before committing the change:
this is what stops Bears from silently orphaning a user's Navidrome favorites/playlists.
Research and sources: `docs/navidrome-pid.md`.

## Running locally

```sh
scripts/dev                                  # API :8000, web http://localhost:5173; Ctrl-C stops both
scripts/dev --api-port 8001 --web-port 5174  # beside another run (e.g. the user's)
```

It enters the dev shell itself, migrates, and runs against an empty `.dev-data/` (gitignored);
a `BEARS_{IMPORT,LIBRARY,DOWNLOADS}_DIR` or `BEARS_DB_PATH` already set wins, the rest comes
from `.env`. `scripts/dev --help` has the rest. To look at a page: `scripts/screenshot [--phone]
/library ...` (PNGs in the gitignored `.screenshots/`, plus its console errors; `--help`).

Everything `flake.nix` provides (`python3`, `uv`, `ruff`, `sqlite`, ...) is only on PATH inside
the dev shell, and agent shells start outside it: run them as
`nix develop --quiet --option warn-dirty false -c <cmd>` (to import `bears`: add
`env PYTHONPATH=backend uv run python`). `git commit` needs no wrapper: the pre-commit hook
re-enters the dev shell itself.

Production stack: README's production section (its folders must exist before
`docker compose up`).

## Checks

`.githooks/pre-commit` (also run on merge commits; enable per clone with
`git config core.hooksPath .githooks`) runs pytest, ruff (the nixpkgs one: `uv run ruff` can't
run on NixOS), the frontend's lint/build/Vitest, the repo's own checks (`scripts/check-*`,
color tokens), and the smoke check when app code under `frontend/` or `backend/` is staged. To check finished work, commit it: the hook is
the check, and a failing hook leaves nothing committed. A docs-only commit (every staged path a
`*.md` outside `backend/`/`frontend/`, or under `.scratch/` or `docs/`) runs only the docs checks
(`check-issue-status`, `check-glossary-copy`, `pytest -m docs`), so it doesn't check the app;
mark any new test that reads the repo's docs `@pytest.mark.docs`.

- Vitest is for pure logic only, as `*.test.ts` beside it: no DOM, no components.
- `uv run pytest -m live` (opt-in, never in the hook) runs real services against
  `tests/fixtures/http/`. Outbound HTTP goes through `bears.core.http`, faked by
  `tests/http_wire.py`.
- The smoke check (`scripts/smoke-check`, after a frontend build) starts the real app offline
  and fails on any console error or a second audio player:
  `backend/bears/tests/smoke/__main__.py`.
- After changing `Dockerfile`, `docker-compose.yml` or `docker-entrypoint.sh`, run
  `scripts/manual-env check` (the real stack, slow, not in the hook).
- Once an issue is committed and the hook passed, suggest the user run `/manual-test`.

## Current state

Built: the `core` kernel, the `importer` (`docs/importer.md`, cover art included), the Library
(`.scratch/library/spec.md`), Discovery slice 1, ListenBrainz Playlists
(`.scratch/discovery/spec.md`), and the `downloader` (`.scratch/downloader/spec.md`: Soulseek via
slskd with Verification, YouTube picks via yt-dlp, the Downloader page and its settings), which
fulfils the Library's and Discovery's Download requests, and the `audio_editor`
(`.scratch/audio-editor/spec.md`: a Trim of one Library track, with cuts, fades and Trim
silence, saved in the same format with Undo). All in `main` (the audio editor since 2026-12-24)
and manual-tested (the downloader's tickets 02 and 07 on 2026-12-26). The manual env's Bears talks to a slskd the agent starts
by hand behind the user's VPN container (`bears-manual-slskd`,
`--network container:gluetun_slskd`). Discovery Search (`.scratch/discovery-search/spec.md`:
Deezer artists, albums and tracks, with artist and album pages) is in `main` since 2026-12-25
and manual-tested (one bug: discovery-backlog 06, multi-artist Library tags aren't In Library
on Search rows). Later Discovery
slices (Deezer playlists/m3u, charts) are still to be grilled.

What's pending (issues to triage or build, and what's built but not yet tried by hand):
`scripts/issues`. Incoming albums (importer-backlog 02, `.scratch/album-review/spec.md`, 7
tickets, in `main`) and the 28 `ready-for-agent` issues of the 2026-12-25 triage (built on the
branch `backlog-run`, not yet merged into `main`) were manual-tested on 2026-12-26; that run filed
importer-backlog 49 and 50 and downloader-backlog 04, and added to 45. Next step: merge
`backlog-run` into `main`, then triage. Issues still needing triage (album-review's follow-ups importer-backlog
44–48 among them) are in `scripts/issues`. Nothing is left to grill. Real-world importer
feedback lands in `.scratch/importer-backlog/` and takes priority when the user reports it.

Commit after each working increment. This section is the resume point after a break: keep it a
snapshot of what's built and the next step; pending work belongs in `.scratch` issues.

## Agent skills

- Issues: local markdown under `.scratch/<feature>/`: `docs/agents/issue-tracker.md`; status
  labels: `docs/agents/triage-labels.md`.
- Domain docs: one `GLOSSARY.md` and `docs/adr/` at the repo root: `docs/agents/domain.md`.
- Before an `/implement-spec` run (orchestrator and each implementer):
  `docs/agents/implement-spec.md`.
- Before a `/prototype`: `docs/agents/prototype.md`.
