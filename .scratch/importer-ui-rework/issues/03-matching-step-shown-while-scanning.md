# 03: Matching step shown while scanning

**What to build:** While an Incoming track is being matched, the list shows which step it's on as text — e.g. "Fingerprinting…", "Looking up AcoustID…", "Searching iTunes…", "Searching Deezer…" — instead of nothing. Matching records its current step on the Incoming track as it progresses and the API exposes it. No percentages.

See spec: `.scratch/importer-ui-rework/spec.md`, slice 3.

**Blocked by:** 02 (List + detail layout with the Candidate list)

**Status:** ready-for-agent

- [ ] Matching records its current step at each stage (steps that are skipped, e.g. AcoustID when unconfigured, are never shown)
- [ ] Step is exposed on the Incoming track in the API and cleared once matching finishes or errors
- [ ] Still-matching rows in the list show the step text
- [ ] Alembic migration for the new column (keep the migration chain linear — see note in 05/06)
- [ ] HTTP-seam test: an Incoming track mid-match reports its step
- [ ] `uv run pytest` and `pnpm build` green
