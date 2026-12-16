# 02: File mode on Accept

**Parent:** `.scratch/importer-backlog/issues/07-change-cover-art.md` (the spec; read it first). Terms: `GLOSSARY.md` → Cover art.

**What to build:** with Cover art mode set to file, Accept keeps art as a Folder cover. If the album folder already has one (`cover.*`, `folder.*` or `front.*`, any case), Accept leaves it alone. Otherwise Accept writes `cover.jpg` or `cover.png` (matching the bytes), taking the image from the selected Candidate's cover first and the file's own Embedded cover second. In every case it then clears all embedded pictures, but only once the Folder cover exists (or when there was no art at all). The detail band captions cover file mode. In embedded mode, the caption warns "Navidrome will show the folder cover" when the album folder already has a Folder cover.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] File mode, folder has a Folder cover: it is untouched, and embedded pictures are cleared
- [ ] File mode, no Folder cover: `cover.<ext>` is written from the Candidate cover, else from the Embedded cover, then embedded pictures are cleared
- [ ] Art is never lost: if no Folder cover could be written but the file had embedded art, it is not cleared
- [ ] Captions for file mode, e.g. "Folder cover · already in album · embedded will be cleared"
- [ ] Embedded mode warns when the album folder already has a Folder cover, and never touches it
