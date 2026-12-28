# 08: `scripts/check` parts

**What to build:** From [What do CI and releases look like?](../../going-public/issues/06-ci-release-pipeline.md): the
hook's steps move into `scripts/check fast|pytest|smoke|docs|all` (`fast` = ruff, `scripts/check-*`,
color tokens, frontend lint/build/Vitest; `smoke` = frontend build then the smoke check; `docs` =
today's docs-only set). `.githooks/pre-commit` only picks parts from what's staged, stays
mandatory, and adds gitleaks (in `flake.nix`). `git diff --check` stays in the hook.

**Acceptance:** the hook behaves as today on a docs-only and a full commit; each part runs alone.

**Blocked by:** None

**Status:** resolved (implemented 2026-12-28)

**Category:** enhancement
