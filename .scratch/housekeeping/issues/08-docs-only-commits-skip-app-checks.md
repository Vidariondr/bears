# 08: A docs-only commit skips the app's tests

**What's wrong:** `.githooks/pre-commit` runs the whole app suite on every commit, whatever is
staged. Only the smoke check is gated on paths:

```sh
echo "pre-commit: pytest"
uv run pytest -q
...
echo "pre-commit: oxlint + type-check + frontend unit tests"
(cd frontend && pnpm --silent lint && pnpm --silent build >/dev/null && pnpm --silent test >/dev/null)

# Tests the frontend/dist just built: only worth its minutes when app code is part of the commit.
if git diff --cached --name-only -- frontend backend ':!backend/bears/tests/manual_env' | grep -q .; then
  echo "pre-commit: browser smoke check"
```

So committing a spec and one glossary entry (`.scratch/discovery-search/spec.md` + `GLOSSARY.md`,
2026-12-24) sat through the full pytest run, ruff, oxlint, the frontend build and Vitest,
none of which can be affected by those files. Grilling, triage, `/manual-test` notes and
CLAUDE.md edits are all commits like this, and they're frequent.

Asked for by the user on 2026-12-24: "we're changing docs here and I don't think we need to run
tests for the app for that".

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

To settle at triage:

- **What counts as app code** (runs ruff, pytest, the frontend lint/build/Vitest; the smoke
  check keeps its own narrower gate). A starting list: `backend/`, `frontend/`, `tests/`,
  `alembic/` (or wherever migrations live), `pyproject.toml`, `uv.lock`, `flake.nix`,
  `flake.lock`, `Dockerfile`, `docker-entrypoint.sh`, `scripts/` (some scripts are read by the
  tests). Safer the other way round: skip only when **every** staged path is docs (`*.md`
  outside `backend/` and `frontend/`, `.scratch/**`, `docs/**`), so a new top-level file
  defaults to the full run.
- **Which checks still run on a docs-only commit:** `git diff --cached --check` (cheap, any
  file), `scripts/check-issue-status` (reads `.scratch/` issues), and
  `scripts/check-glossary-copy`, because it reads `GLOSSARY.md`: a new term without
  `_UI label_: yes` can turn an existing backend message into a failure. Run it whenever
  `GLOSSARY.md` is staged. Check whether the backend tests read any `.md` too (CLAUDE.md,
  GLOSSARY.md) before calling them unaffected.
- **Merge commits:** CLAUDE.md says the hook also runs on merges. A merge brings in app code
  from a branch, so the path check must compare against what the merge commit stages (for a
  merge, `git diff --cached` against `HEAD` lists the branch's changes too, which is what we
  want). Verify that while writing the brief.
- Update CLAUDE.md "Checks" ("To check finished work, commit it: the hook is the check") so a
  docs-only commit isn't read as having checked the app.
