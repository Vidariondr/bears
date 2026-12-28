# Contributing

## Setup

```sh
nix develop          # provides python, uv, node, pnpm, ffmpeg, chromaprint
uv sync --dev
uv run alembic upgrade head
cd frontend && pnpm install
```

Not on Nix? Install Python 3.12, uv, Node 22, pnpm, ffmpeg, and chromaprint yourself, then run
the same commands.

## Working on one module

Each module under `backend/bears/modules/<name>/` has its own `README.md` with exact steps to
run just that module (env vars to point it at a scratch folder, a curl command to hit it).
You don't need the other modules enabled — set `BEARS_MODULE_<OTHER>_ENABLED=false` for the
ones you're not touching if you want to confirm your change didn't accidentally couple to them.

## Module boundary rule

See `docs/architecture.md`. In short: a module only imports from `bears.core` and itself,
never from another module.

## Tag/file-write code

Anything that edits tags or moves files in the library must call
`bears.core.pid.check_pid_impact` first and surface its result to the user before committing —
see `docs/navidrome-pid.md` for why.

## Tests

`scripts/check all` runs every check (`scripts/check fast|pytest|smoke|docs` runs one part);
`.githooks/pre-commit` runs the parts a commit needs (`git config core.hooksPath .githooks` to
enable it). More in CLAUDE.md's "Checks" section.

## Before opening a PR

- Keep changes scoped to one module where possible — it's the whole point of the layout.
- Update the relevant module's `README.md` if its behavior or standalone-run instructions
  changed.
- Update `CLAUDE.md`'s "current state" section if you've changed what's implemented.
