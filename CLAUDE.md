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
the jobs table. Any module can be turned off by listing it in `BEARS_DISABLED_MODULES` (its
routes, page, jobs and timers go; its data stays). Full rule and rationale:
`docs/architecture.md`.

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
/library ...` (PNGs in the gitignored `.screenshots/`, plus its console errors; `--help`). The
README's images: `scripts/readme-screenshots` (a made-up library; rewrites `docs/images/`; needs
a frontend build).

Everything `flake.nix` provides (`python3`, `uv`, `ruff`, `sqlite`, ...) is only on PATH inside
the dev shell, and agent shells start outside it: run them as
`nix develop --quiet --option warn-dirty false -c <cmd>` (to import `bears`: add
`env PYTHONPATH=backend uv run python`). `git commit` needs no wrapper: the pre-commit hook
re-enters the dev shell itself.

Production stack: `docs/install.md` (its folders must exist before `docker compose up`).

## Checks

The checks live in `scripts/check`, in parts: `fast` (ruff, the repo's own `scripts/check-*`,
color tokens, the frontend's lint/build/Vitest), `pytest`, `smoke` (frontend build, then the smoke
check), `docs`, or `all`; each runs alone (`scripts/check pytest`). `.githooks/pre-commit` (also
run on merge commits; enable per clone with `git config core.hooksPath .githooks`) runs
`git diff --check` and gitleaks on the staged changes, then `scripts/check --staged`: `fast` and
`pytest`, plus `smoke` when app code under `frontend/` or `backend/` is staged. To check finished
work, commit it: the hook is the check, and a failing hook leaves nothing committed. A docs-only
commit (every staged path a `*.md` outside `backend/`/`frontend/`, or under `docs/`) runs only
the `docs` part (`check-glossary-copy`, `pytest -m docs`), so it doesn't check the app; mark any new test that reads the repo's docs
`@pytest.mark.docs`. A made-up key in a test that gitleaks flags gets a `gitleaks:allow` comment.

- Vitest is for pure logic only, as `*.test.ts` beside it: no DOM, no components.
- `uv run pytest -m live` (opt-in, never in the hook) runs real services against
  `tests/fixtures/http/`. Outbound HTTP goes through `bears.core.http`, faked by
  `tests/http_wire.py`.
- The smoke check (`scripts/smoke-check`, after a frontend build) starts the real app offline
  and fails on any console error or a second audio player:
  `backend/bears/tests/smoke/__main__.py`.
- GitHub CI (`.github/workflows/ci.yml`, not runnable locally) runs the `fast`, `pytest` and
  `smoke` parts as jobs, then builds, boot-checks and publishes the image; its shell steps are
  `scripts/ci/*`, tested in `test_scripts_ci.py`. Pin any new action to a full SHA with a
  `# vX.Y.Z` comment (`test_github_automation.py` checks).
- After changing `Dockerfile`, `docker-compose.yml` or `docker-entrypoint.sh`, build the image
  and run `scripts/ci/image-boot-check <image>` on it (slow, not in the hook), and tell the user:
  the maintainer tries the real stack by hand.
- Once an issue is committed and the hook passed, suggest the user test it by hand.

## Current state

Built, in `main` and manual-tested (the last run 2026-12-26):

- `core` kernel; `importer` (`docs/importer.md`) with Incoming albums
  (`docs/specs/album-review.md`)
- Library (`docs/specs/library.md`)
- Discovery: ListenBrainz Playlists (`docs/specs/discovery.md`) and Search
  (`docs/specs/discovery-search.md`)
- `downloader` (`docs/specs/downloader.md`): Soulseek via slskd with Verification, YouTube
  via yt-dlp; fulfils the Library's and Discovery's Download requests
- `audio_editor` (`docs/specs/audio-editor.md`): Trim one Library track, with Undo

Still to grill: later Discovery slices (Deezer playlists/m3u, charts).

Also in `main` (merged 2026-12-29), manual-tested 2026-12-29 where a person can see it:
importer-backlog 51 (AcoustID user key) and launch slices 01–15 (the launch spec, now in
`private/launch/`):
settings under `BEARS_*` only, `BEARS_DISABLED_MODULES`, request and data hardening, safe
upgrades, AGPL licensing, `scripts/check`, GitHub automation (untested until the push),
Navidrome 0.66, README screenshots, stranger and contributor docs, the private repo
(`private/`) and the public-tree scrub. Four standing cases weren't run by hand that time
(launch 04's and importer 51's Comments): the next run touching covers, AcoustID or slskd tries
them. Bears isn't deployed anywhere yet; only this dev env runs it.

Also in `main` (2026-12-29): importer-backlog 53, Accept sets a replaced library file and old
Folder covers aside (built, not yet tried by hand).

The cut (launch 17, 2026-12-29): the tracker is GitHub Issues; `.scratch/` left the tree (closed
issues are in git history; the open ones wait in `private/open-issues/` for launch 18 to
recreate them). Pending work: `scripts/issues`. Next step: launch 18 (GitHub settings, labels,
the issue migration), 19 (CI green) and 20 (first release), in `private/launch/issues/`; then
hand-test 53 and build the state-folder guard (library-backlog 09, `ready-for-agent`). Triage the
`needs-triage` issues alongside. Real-world importer feedback lands as `importer` issues and
takes priority when the user reports it.

Commit after each working increment. This section is the resume point after a break: keep it a
snapshot of what's built and the next step; pending work belongs in GitHub issues.

## Agent skills

- Issues: GitHub Issues via `gh` (in the dev shell; `! gh auth login` once), specs in
  `docs/specs/`: `docs/agents/issue-tracker.md`; labels: `docs/agents/triage-labels.md`.
- Domain docs: one `GLOSSARY.md` and `docs/adr/` at the repo root: `docs/agents/domain.md`.
- Before an `/implement-spec` run (orchestrator and each implementer):
  `docs/agents/implement-spec.md`.
- Before a `/prototype`, or deleting a `prototype/*` branch: `docs/agents/prototype.md`.
- An outside pull request is read only until the maintainer has reviewed it:
  `docs/agents/outside-prs.md`.
