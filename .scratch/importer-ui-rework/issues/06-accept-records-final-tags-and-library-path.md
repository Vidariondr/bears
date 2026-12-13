# 06: Accept records final tags and library path

**What to build:** Accept stores exactly what it wrote and where: the final tags (Candidate merged with any manual edits) and the library path the file was moved to. Recently handled now also lists accepted Incoming tracks from the last 7 days, showing those final tags and the library path. Rows accepted before this change show "details not recorded". No Undo on accepted entries — changes to library files belong to the tag editor.

See spec: `.scratch/importer-ui-rework/spec.md`, slice 2.

**Blocked by:** 05 (Reject means "wrong file", with Undo) — it introduces the Recently handled section

**Status:** ready-for-agent

- [ ] Accept persists final tags and library path on the Incoming track
- [ ] Recently handled lists accepted + rejected Incoming tracks from the last 7 days, newest first
- [ ] Accepted entries show final tags and library path, or "details not recorded" for older rows; no Undo
- [ ] Alembic migration for the new columns; chain stays linear after 05
- [ ] HTTP-seam test: accept with a manual edit stores the edited value and the real target path (also under a custom layout template)
- [ ] `uv run pytest` and `pnpm build` green
