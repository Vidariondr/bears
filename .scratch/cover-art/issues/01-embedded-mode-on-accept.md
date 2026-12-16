# 01: Embedded mode on Accept, with a cover preview

**Parent:** `.scratch/importer-backlog/issues/07-change-cover-art.md` (the spec; read it first). Terms: `GLOSSARY.md` → Cover art.

**What to build:** Accept writes cover art for the first time, in embedded mode. Without a Chosen cover, Accept keeps a file's existing Embedded cover, or embeds the selected Candidate's cover when the file has none. The Cover art mode setting (embedded/file, default embedded) appears in Settings next to the layout template; file mode itself is ticket 02. The detail band shows the cover Accept will produce, with a caption giving source, resolution and action, instead of the raw Candidate cover.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] The core tag layer can read the front cover, write a front cover (replacing only the front picture), and clear all pictures, for MP3, FLAC, MP4/M4A, Ogg Vorbis and Opus; JPEG/PNG only, detected by magic bytes
- [x] Cover art mode setting, default embedded, editable in Settings
- [x] iTunes Candidate covers use the 1200×1200 URL and Deezer uses `cover_xl`
- [x] Accept in embedded mode: an existing Embedded cover is kept; a missing one is filled from the selected Candidate's cover
- [x] A failed cover download doesn't block Accept; the UI shows a warning
- [x] The current Embedded cover of an Incoming track can be fetched by the UI
- [x] The detail band previews the resulting cover with a caption, e.g. "Embedded · 1000×1000 · kept" or "From iTunes · 1200×1200 · will embed" (resolution from the browser)
- [x] Smoke check still passes, and covers the new caption
