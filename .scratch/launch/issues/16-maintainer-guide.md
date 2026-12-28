# 16: Maintainer workflow guide

**What to build:** In the private repo, a guide to the whole loop: spec → implement → debug → review
→ manual test → release, naming the public and private skills and scripts each step uses. Sections
for: **Release** (bump the tested Navidrome version when re-verified; write the CHANGELOG section;
push `vX.Y.Z`; add the DB snapshot to the upgrade test; edit and publish the draft release),
**Dependabot PRs** (incl. moving the Playwright pin by hand on a flake bump), **Outside PRs** (read
only → review → `scripts/pr-checkout` → `/manual-test` → merge that commit; `needs-manual-test`),
and the manual-test-cases conventions moved out of `docs/agents/issue-tracker.md`.
Written with the maintainer.

**Blocked by:** 14

**Status:** ready-for-human

**Category:** documentation
