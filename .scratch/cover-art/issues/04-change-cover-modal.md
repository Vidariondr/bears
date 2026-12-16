# 04: Change cover modal and Chosen cover

**Parent:** `.scratch/importer-backlog/issues/07-change-cover-art.md` (the spec; read it first). Terms: `GLOSSARY.md` → Cover art.

**What to build:** a "Change cover" button on the detail panel opens a modal of tiles, each showing source and resolution. The tiles are: the current Embedded cover, the album's current Folder cover (each an empty tile when missing or when the album is new), every Candidate's cover, and "Use default". Picking a tile makes it the Chosen cover. It is downloaded and checked (JPEG/PNG only) when picked and stored in Bears' data folder. It survives selecting a different Candidate, until "Use default". On Accept, embedded mode replaces only the front-cover picture, and file mode overwrites the album's Folder cover, which the UI labels "Replace album cover". The stored image is removed on Accept and when the track is purged.

**Blocked by:** 02

**Status:** ready-for-agent

- [x] The modal lists current Embedded and Folder covers (empty tiles when missing), all Candidate covers, and Use default
- [x] Picking a cover validates it immediately; a bad image fails in the modal, not at Accept
- [x] The Chosen cover persists across Candidate changes and page reloads, until Use default
- [x] Accept with a Chosen cover: embedded mode replaces the front picture only; file mode overwrites the Folder cover and clears embedded pictures
- [x] The detail band caption reflects the Chosen cover ("will replace embedded" / "Will replace album cover")
- [x] Stored Chosen cover files are cleaned up on Accept and purge
- [x] Smoke check opens the modal and picks a cover, offline
