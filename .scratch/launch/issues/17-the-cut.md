# 17: The cut

**What to build:** A session with the maintainer, in this order:

1. **Tracker switch commit** ([Where do issues live once Bears is public?](../../going-public/issues/02-where-issues-live.md)):
   `gh` in `flake.nix`; `docs/agents/issue-tracker.md` and `triage-labels.md` rewritten for GitHub
   Issues (conventions kept, storage via `gh`, `manual-check-pending`, area labels, `wayfinder:*`);
   `scripts/issues` becomes a `gh` query; `scripts/check-issue-status` and its hook step retired;
   the `issues` skill and CLAUDE.md's pending-work pointer updated. Note every open `.scratch` issue
   (for slice 18), move this spec and the going-public map into `private/`, delete every
   `.scratch/*/issues/` file and leftover.
2. Delete the `worktree-agent-*` branches. On a fresh clone, one `git filter-repo` pass: replace the
   ListenBrainz and OS usernames, drop the manual-env paths, keep only `main`.
3. gitleaks over the rewritten history; stop on any hit.
4. Create `github.com/Vidariondr/bears` **public** and push `main`. Signed commits from here on.

**Blocked by:** 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16

**Status:** ready-for-human

**Category:** housekeeping
