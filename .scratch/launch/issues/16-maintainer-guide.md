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

**Status:** resolved (written 2026-12-29)

**Category:** documentation

## Comments

- 2026-12-29: written with the maintainer as `private/docs/maintainer.md`, command by command
  (the maintainer asked for that after the first draft). Decided: outside and Dependabot PRs are
  squash-merged pinned to the reviewed sha (`gh pr merge --squash --match-head-commit`); green CI
  is enough for grouped minor/patch Dependabot updates, a manual test first for majors, the base
  image, yt-dlp, tag/audio libraries and the flake; releases when worth it, no schedule; a
  version's DB snapshot goes in the release commit, before the tag. The manual-test conventions
  had already moved to the private repo in slices 14/15; `docs/agents/issue-tracker.md` keeps
  only the generic "manual check pending" bullet. `/manual-test` now checks each case marked pass
  left its trace.
