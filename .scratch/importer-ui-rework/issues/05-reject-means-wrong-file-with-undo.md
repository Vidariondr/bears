# 05: Reject means "wrong file", with Undo

**What to build:** Reject now means "this is the wrong file (not the right song, or a bad rip)". Rejecting moves the file out of the import folder into a rejected area inside it (a dot-directory the watcher ignores) and records where it went. Rejected files older than 7 days are deleted on the watcher's poll. A collapsible "Recently handled" section on the page lists rejected Incoming tracks from the last 7 days with an Undo action that moves the file back and makes it reviewable again (re-matching is fine). The Reject button gets a tooltip: "Not the right song, or a bad rip".

This also fixes the existing bug where a rejected file still in the import folder is re-detected on the next poll and comes straight back for review.

See spec: `.scratch/importer-ui-rework/spec.md`, slice 2.

**Blocked by:** 02 (List + detail layout with the Candidate list)

**Status:** ready-for-agent

- [ ] Reject moves the file into the rejected area and stores its location on the Incoming track
- [ ] Watcher ignores the rejected area; a rejected Incoming track is never re-detected
- [ ] Watcher deletes rejected files older than 7 days
- [ ] Undo action: moves the file back, Incoming track becomes reviewable again; refused if the file is gone
- [ ] Recently handled section (collapsed by default) lists last-7-days rejected Incoming tracks with Undo
- [ ] Alembic migration for the new column; build after 03 so the migration chain stays linear
- [ ] Watcher-seam tests (`poll_once`): rejected file not re-detected; rejected area ignored; >7-day files purged
- [ ] HTTP-seam tests: reject moves the file; undo restores it
- [ ] `uv run pytest` and `pnpm build` green
