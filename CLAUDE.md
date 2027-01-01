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

The checks live in `scripts/check` (its header lists the parts and what `--staged` picks).
To check finished work, commit it: `.githooks/pre-commit` (enable per clone with
`git config core.hooksPath .githooks`) runs gitleaks and `scripts/check --staged`, and a failing
hook leaves nothing committed. A docs-only commit runs only the `docs` part, so mark any new test
that reads the repo's docs `@pytest.mark.docs`. A made-up key in a test that gitleaks flags gets
a `gitleaks:allow` comment.

- Vitest is for pure logic only, as `*.test.ts` beside it: no DOM, no components.
- A flaky test is hunted under load with `scripts/stress` (`--help`; `--smoke` for the browser
  smoke check), never hand-written loops.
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

Still to grill: later Discovery slices (Deezer playlists/m3u, charts). Also built: the launch
work (launch 01–19, the spec in `private/launch/`), public on GitHub since 2026-12-29;
**v0.1.0 released 2026-12-30** and **v0.2.0 released 2026-12-31** (ghcr `:0.2.0`/`:0.2`/
`:latest`, public; the GitHub Release is published), running on the maintainer's server from
`:edge` (launch 20 done). 0.2.0 holds `BEARS_PORT` (#37, default 4545, Breaking) and the first
install's findings: #36 (yt-dlp cache in the state folder), #38 (smoke flakes; `scripts/stress
--smoke`), #39 (an unmounted `/data` folder refuses start, Breaking), #40 (no Library list
reloads during a scan; the first scan's progress screen), all tested by hand 2026-12-31; #23
(importer-backlog 53), tested by hand 2026-12-30. Four cases weren't run by hand (launch 04's
and importer 51's Comments): the next run touching covers, AcoustID or slskd tries them.

Pending work: `scripts/issues`. Built and tested by hand 2027-01-01: #9 (a pasted link listed
at once), #26 (state folder inside a music folder refuses start), #31 (a restarted Soulseek
attempt picks up slskd's transfer; the agent ran it, every peer timed out for the maintainer,
evidence on #46), #43 (import folder required only while the Importer or Downloader is on); #42
(four smoke flakes, plus an Importer watcher race that lost Accept/Reject) closes on push. Open: the old issues
#10–#35 but #26 and #31, all `needs-triage`; all `needs-triage`: #44 the slskd folder docs (the maintainer reworks
them by hand), #46 an offline Soulseek peer shouldn't count toward the 5 tries, #47 choose a
track's spot on an album, #48 dismiss a Leftover folder (a Syncthing folder), #49 three more smoke
flakes (#42's stress runs); closed wontfix 2026-12-31: #45 (the Surfshark extension's autofill
blocked the page) and #41 Library pages (`.out-of-scope/library-pages.md`)). Next step:
push `main` (not yet pushed), then `/triage` #46–#49.
Real-world feedback from the maintainer's install
lands as issues and takes priority when the user reports it.

Commit after each working increment. This section is the resume point after a break: keep it a
snapshot of what's built and the next step; pending work belongs in GitHub issues.

## Agent skills

- Issues: GitHub Issues via `gh`, specs in `docs/specs/`: `docs/agents/issue-tracker.md` (also
  signing in and pushing); labels: `docs/agents/triage-labels.md`.
- Domain docs: one `GLOSSARY.md` and `docs/adr/` at the repo root: `docs/agents/domain.md`.
- Before an `/implement-spec` run (orchestrator and each implementer):
  `docs/agents/implement-spec.md`.
- Before a `/prototype`, or deleting a `prototype/*` branch: `docs/agents/prototype.md`.
- An outside pull request is read only until the maintainer has reviewed it:
  `docs/agents/outside-prs.md`.
