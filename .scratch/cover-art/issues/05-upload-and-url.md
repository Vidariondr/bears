# 05: Upload and URL in the Change cover modal

**Parent:** `.scratch/importer-backlog/issues/07-change-cover-art.md` (the spec; read it first). Terms: `GLOSSARY.md` → Cover art.

**What to build:** the Change cover modal gets an upload drop zone and a URL box. Each one produces a Chosen cover through the same download-and-check path as ticket 04, with a clear error for a non-JPEG/PNG file or a dead link.

**Blocked by:** 04

**Status:** ready-for-agent

- [ ] Uploading a JPEG or PNG makes it the Chosen cover
- [ ] Pasting a URL to a JPEG or PNG makes it the Chosen cover
- [ ] Other formats, oversized files and unreachable URLs show a clear error in the modal
