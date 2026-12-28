# 14: Extract the private repo

**What to build:** From [What does the public repo contain?](../../going-public/issues/03-what-ships.md): on a separate
clone, `git filter-repo --path` keeps `docker-compose.manual.yml`, `scripts/manual-env`,
`docs/manual-test-cases.md`, `backend/bears/tests/manual_env/`, `.claude/skills/manual-test/`,
`.scratch/manual-env-real-music/`, `.scratch/manual-test-no-resets/` with history; the package is
renamed to top-level `bears_manual`, run with `PYTHONPATH=backend:private`; pushed to a private
Forgejo repo and cloned into a gitignored `private/` in the public checkout. Add
`scripts/pr-checkout <PR> <sha>` there (refuses unless the PR head is the reviewed commit). Public
pytest and the hook never touch `private/`; `bears.tests.smoke` stays the shared interface. The
files are not yet deleted from the public tree (slice 15).

**Manual step:** the maintainer creates the empty private Forgejo repo.

**Acceptance:** `/manual-test`'s environment starts from `private/` and the private tests pass.

**Blocked by:** None

**Status:** ready-for-agent

**Category:** enhancement
