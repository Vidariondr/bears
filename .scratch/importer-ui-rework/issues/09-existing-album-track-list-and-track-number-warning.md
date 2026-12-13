# 09: Existing album track list and track-number warning

**What to build:** When the selected Candidate adds to an Existing album, the detail panel lists the tracks already in that album folder (track number + title from their tags, falling back to filename) so gaps and duplicates are visible, and warns when the selected Candidate's track number is already taken in that album.

See spec: `.scratch/importer-ui-rework/spec.md`, slices 3–4.

**Blocked by:** 08 (Existing album follows the layout template, with a prominent badge)

**Status:** ready-for-agent

- [ ] API exposes the Existing album's current tracks for a Candidate (track number, title; filename fallback)
- [ ] Track-number-taken flag for the selected Candidate
- [ ] Detail panel shows the track list and the warning
- [ ] HTTP-seam tests with real fixture files in a library album folder: listing, taken track number, free track number
- [ ] `uv run pytest` and `pnpm build` green
