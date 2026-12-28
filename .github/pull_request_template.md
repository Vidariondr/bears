<!-- Thanks for the PR. CONTRIBUTING.md has the details behind each line below. -->

**Issue:** <!-- "Fixes #123", or "none" -->

## What it changes

<!-- A few lines: what a user (or a developer) sees differently. -->

## How I tested it

<!-- What you ran and what you tried by hand. Whoever opens the PR owns every line in it,
     agent-written or not. -->

## Checklist

- [ ] A module under `backend/bears/modules/` imports only from `bears.core` and itself
      (`docs/architecture.md`).
- [ ] Code that edits tags or moves library files calls `bears.core.pid.check_pid_impact` first
      and shows its result before the change (`docs/navidrome-pid.md`), or this PR has none.
- [ ] This PR changes tooling: `.githooks/`, `.claude/`, `CLAUDE.md`, `docs/agents/`, `flake.nix`, `flake.lock`, `scripts/`, `frontend/scripts/`, `frontend/package.json`, `Dockerfile`, `docker-entrypoint.sh`, `.github/`, `uv.lock` or `frontend/pnpm-lock.yaml` (the maintainer reads those changes line by line). Leave it unticked if not.
