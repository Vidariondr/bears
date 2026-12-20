# 02: Run the pre-commit checks on merge commits

**Status:** resolved (2026-12-20)

**Blocked by:** None

From the Library build's retro (2026-12-19). A non-fast-forward `git merge` commits without
`.githooks/pre-commit`, so the Library's parallel implementers ran ruff/pytest/frontend/smoke
by hand after each merge. Add `.githooks/pre-merge-commit` that runs `.githooks/pre-commit`
(git runs that hook for merge commits; check `git help hooks` for the exact conditions, e.g. it
is skipped when the merge stops on conflicts, where the resolving `git commit` runs pre-commit
anyway). Check the smoke check's "something staged under frontend/ or backend/" test still
works for a merge, and mention the hook next to pre-commit in CLAUDE.md "Testing".
