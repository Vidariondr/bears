# 06: Cover search in the Change cover modal

**Parent:** `.scratch/importer-backlog/issues/07-change-cover-art.md` (the spec; read it first). Terms: `GLOSSARY.md` → Cover art.

**What to build:** the modal gets a search box, pre-filled with album artist + album from the selected Candidate and editable. It searches album covers on iTunes (high-res), Deezer (`cover_xl`), and the Cover Art Archive through a MusicBrainz release search, all without API keys. Results appear as tiles with source and resolution, and picking one makes it the Chosen cover.

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] The search returns tiles from all three sources; one source failing doesn't hide the others' results
- [ ] Picking a result makes it the Chosen cover
- [ ] The smoke check uses fake cover-search sources (offline) and exercises a search
