# 08: Existing album follows the layout template, with a prominent badge

**What to build:** Existing album detection renders the album folder from the configured library layout template rather than a hard-coded album-artist/album path, so it keeps working after the template is changed. Each Candidate row in the detail panel carries a prominent badge when it would add to an Existing album: "Adds to *Doolittle* (8 tracks already)". Candidates are not re-ranked by it (Accept indexes Candidates by position).

See spec: `.scratch/importer-ui-rework/spec.md`, slices 3–4. Glossary: Existing album.

**Blocked by:** 02 (List + detail layout with the Candidate list)

**Status:** ready-for-agent

- [ ] Detection derives the album folder from the layout template (directory part of the rendered path), with the same sanitization as accept
- [ ] Works for both automatic and manually searched Candidates
- [ ] Prominent Existing album badge on Candidate rows
- [ ] Candidate order unchanged
- [ ] HTTP-seam tests: default template; a custom template (e.g. including year) where the old hard-coded check would have missed
- [ ] `uv run pytest` and `pnpm build` green
