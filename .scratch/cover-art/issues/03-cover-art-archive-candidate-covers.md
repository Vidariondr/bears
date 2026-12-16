# 03: Cover Art Archive covers for MusicBrainz and AcoustID Candidates

**Parent:** `.scratch/importer-backlog/issues/07-change-cover-art.md` (the spec; read it first). Terms: `GLOSSARY.md` → Cover art.

**What to build:** MusicBrainz and AcoustID Candidates, which have no cover today, get one from the Cover Art Archive using the release id. It shows in the Candidate list and is the cover Accept uses for that Candidate.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] MusicBrainz and AcoustID Candidates with a release id carry a Cover Art Archive front-cover URL (a large size, not a thumbnail)
- [ ] Candidates without a release id, or releases with no art, still show the "no cover" placeholder without console errors
- [ ] Tests use fakes; nothing hits the network
