# Contributing to Bears

Bears is a one-person hobby project. Issues and pull requests are welcome on anything, and are
read when the maintainer can get to them: there's no promised response time, and a quiet week
isn't a no.

Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md). Security problems go
through private reporting, never a public issue: see [SECURITY.md](SECURITY.md). Questions and
loose ideas fit best in Discussions.

## Before you start

**Open an issue first for a big change.** It saves you work if it isn't a direction Bears is
going: a pull request that doesn't fit may be closed. This is advice, not a rule; small fixes can
go straight to a pull request.

**What the labels mean:**

- `needs-triage`: new; the maintainer hasn't looked at it yet.
- `needs-info`: waiting for more information from whoever opened it.
- `ready-for-agent`: fully specified. Anyone (or their coding agent) may take it.
- `ready-for-human`: reserved for the maintainer.
- `wontfix`: won't be done.
- `good first issue`: small and self-contained, a good start.
- `needs-manual-test`: an open pull request the maintainer will try by hand before merging.
- `touches-tooling`: set automatically on a pull request that changes the hook, scripts, CI,
  the Nix flake, the Dockerfile, lockfiles or agent instructions.
- `manual-check-pending`: the maintainer's own merged work, not yet tried by hand.

An area label (`importer`, `library`, `discovery`, `downloader`, `audio-editor`,
`housekeeping`) says which part of Bears an issue is about.

**Claiming an issue:** comment "I'll take this" on it, and the maintainer assigns it to you.

## Stack

- Backend: Python 3.12, FastAPI, SQLAlchemy (async) with SQLite, Alembic,
  [uv](https://docs.astral.sh/uv/).
- Frontend: React, TypeScript, Vite, Tailwind CSS v4, [pnpm](https://pnpm.io/).
- Background jobs: an in-process asyncio worker over a SQLite `jobs` table (no Redis or Celery).
- Shipped as one Docker image serving the API and the built frontend, run beside the user's own
  Navidrome and slskd.

## Setup

The supported setup is [Nix](https://nixos.org/download/) with flakes enabled: `flake.nix` is a
dev shell with every tool the project uses (Python, uv, Node, pnpm, ffmpeg, chromaprint, ruff,
gitleaks, ...). The repo's scripts enter it themselves, so you rarely need `nix develop` by hand.

Without Nix it's best-effort: install the tools `flake.nix` lists yourself and set
`BEARS_DEV_SHELL=1` so the scripts don't try to enter the shell. Pull requests are checked in
CI either way.

## Running locally

```sh
scripts/dev                                  # API on :8000, web on http://localhost:5173
scripts/dev --api-port 8001 --web-port 5174  # beside another run
```

`scripts/dev` installs the dependencies, migrates the database and starts the backend
(`uvicorn --reload`) and the frontend dev server together; Ctrl-C stops both. The frontend dev
server sends `/api/*` to the backend.

It runs against throwaway folders under `.dev-data/` (gitignored; delete it to start over) with
an empty library. That comes from four settings it sets for a local run only:
`BEARS_IMPORT_DIR`, `BEARS_LIBRARY_DIR`, `BEARS_DOWNLOADS_DIR` and `BEARS_DB_PATH`. Leave them
alone in a real install, where the Docker image's paths are right; one already set in your
environment wins over `scripts/dev`'s. `scripts/dev --help` has the rest.

Every other setting comes from a `.env` at the repo root: copy `.env.example` and follow its
comments, which say what a local run reads. You need your own Navidrome to point it at; slskd and
the keys are optional.
To look at a page without a browser, `scripts/screenshot /library` saves a PNG under
`.screenshots/` (`--help` for more). After a UI change, `scripts/readme-screenshots` redoes the
README's images in `docs/images/` from a made-up library (build the frontend first).

## Settings

Every setting is a field on `Settings` in `backend/bears/config.py`, with a comment saying what
it does, and is read from the environment (or `.env`) as `BEARS_` plus the field's name in
capitals, and only under that name. A new setting is a new field there, plus a line in
`docker-compose.yml` (and in `.env.example` if it's a secret); the field is all the start check
needs to know the name. A setting users set is public: document it in `docs/install.md`'s
Settings table, where renaming it counts as breaking.

At start Bears checks its environment: it refuses to start without a setting in `REQUIRED`
(those default to empty), or with a name on `REMOVED_NAMES`, naming what to set instead, and
logs a warning for any other `BEARS_*` name it doesn't know, with the closest real setting.
Renaming or removing a setting adds its old name to `REMOVED_NAMES` (append-only), mapped to
what replaces it, so an install still setting it is told instead of silently ignored. A
variable for dev tooling only (scripts, the dev shell) is named `BEARS_DEV_*`, which the check
skips.

## Testing

```sh
scripts/check all        # everything CI runs
scripts/check fast       # ruff, the repo's own checks, frontend lint, build and Vitest
scripts/check pytest     # the backend tests, offline
scripts/check smoke      # starts the real app in a browser, offline
uv run pytest -m live    # opt-in: real outside services (needs your keys in .env)
```

The pytest suite never touches the network: outbound requests go through `bears.core.http` and
are answered by test doubles (`backend/bears/tests/http_wire.py`). Vitest tests are for pure
frontend logic, as `*.test.ts` beside the code.

The pre-commit hook runs the parts a commit needs (plus a secrets scan). It's optional, but it
catches in a few minutes what CI would catch later:

```sh
git config core.hooksPath .githooks
```

## Project structure

- `backend/bears/core/`: what the modules share (database, jobs, the Library's data, tags and
  covers, outside services, settings). `backend/bears/config.py`: the settings.
- `backend/bears/modules/`: `discovery`, `downloader`, `importer`, `library`, `audio_editor`.
  Each has a `README.md` saying what it does and where its API is.
- `frontend/src/`: the app shell (`app/`), shared pieces (`shared/`) and one folder per module
  (`modules/`). Colors are named tokens in `frontend/src/index.css`.
- `docs/architecture.md`: the module layout and why it's split that way. `GLOSSARY.md`: the words
  Bears uses for things. `CODING_STANDARDS.md`: what review looks for.

Two rules hold everywhere:

- **Module boundary.** A module imports only from `bears.core` and itself, never another module,
  so any module can be turned off. A test checks this. Details in `docs/architecture.md`.
- **Navidrome IDs.** Code that edits tags or moves library files calls
  `bears.core.pid.check_pid_impact` first and shows the user its result before the change. That
  is what stops Bears silently losing someone's Navidrome favorites, ratings and playlist
  entries. Details in `docs/navidrome-pid.md`.
- **Migrations are one chain, never rewritten.** A schema change is a new Alembic migration in
  `backend/migrations/versions/`; a released one is never edited, squashed or deleted, so an
  upgrade that skips versions still works. `backend/bears/tests/test_upgrade.py` migrates every
  release's database snapshot (`backend/bears/tests/fixtures/db-snapshots/`) to the newest.

`CLAUDE.md` and `docs/agents/` are instructions for coding agents; they're useful background for
people too.

## Opening a pull request

- **CI has to be green.** It runs the same checks as `scripts/check all`, and builds and starts
  the Docker image. A first-time contributor's run waits for the maintainer to approve it.
- Fill in the template: the linked issue (if any), how you tested it, and the checklist.
- Keep a change to one module where you can, and update that module's `README.md` if what it
  does changed.
- Pull requests written with a coding agent are welcome, no disclosure needed. Whoever opens the
  pull request owns every line of it and says how they tested it.
- Changes to tooling (the files `touches-tooling` covers) are read line by line, so they take
  longer to review.
- **Pull requests that change behaviour may wait for the maintainer to test them by hand** before
  merging.
- Pull requests are squash-merged.
- There's no CLA. Your contribution is licensed under the project's license,
  AGPL-3.0-or-later (see `LICENSE`).
