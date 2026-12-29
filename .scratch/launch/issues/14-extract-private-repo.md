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

**Status:** resolved (implemented 2026-12-29)

**Category:** enhancement

## Comments

2026-12-28 (implementer): the agent sandbox refuses `git filter-repo` in every repository, so
the private repo is built by a kit the maintainer runs: `build-private-repo` (clone of this
repo at `120703c`, `filter-repo --path` on the seven paths with history, a check that the
filtered tip is the tree the patches were made on, then `git am` of two commits: the move to a
top-level `bears_manual` run with `PYTHONPATH=backend:private`, and `scripts/pr-checkout`; origin
set to the Forgejo repo, `core.hooksPath .githooks`, `scripts/test`). The patches were checked
to apply onto that tree; the private tests (86) pass against this branch, and `manual-env check`
from the private copy started the real compose stack (Bears up, no restarts, files owned by the
user). Public side: `/private/` gitignored and docker-ignored, public pytest and ruff skip it,
`scripts/manual-env` and the `/manual-test` skill hand over to `private/`.

2026-12-29 (implementer of 15): the maintainer built and pushed the private repo (`private/` main = `a0654d5`, matching its origin); resolved.
