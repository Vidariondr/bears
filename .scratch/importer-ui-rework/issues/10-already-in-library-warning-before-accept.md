# 10: "Already in library" warning before Accept

**What to build:** Before the user clicks Accept, the detail panel shows an inline warning when the selected Candidate (or the manual-edit form) would land on a library path where a file already exists: "This track already exists in your library at …", including the specific Navidrome PID verdict from the core tags module. Accept still returns a conflict without force, and the in-page "Replace anyway" confirmation remains — the user is warned twice because the inline warning can be missed.

Navidrome PID rule (CLAUDE.md) applies. See spec: `.scratch/importer-ui-rework/spec.md`, slice 3.

**Blocked by:** 01 (Core tags module and PID fix), 02 (List + detail layout with the Candidate list)

**Status:** ready-for-agent

- [ ] API gives, for an Incoming track + selected Candidate (or override tags), the target library path, whether a file exists there, and the PID verdict
- [ ] Inline warning in the detail panel, updated when the selected Candidate changes
- [ ] Accept without force still conflicts; "Replace anyway" confirmation still required
- [ ] HTTP-seam tests: no collision; collision with PID-safe change; collision with PID-changing change (MusicBrainz ID)
- [ ] `uv run pytest` and `pnpm build` green
