# 20: Track modal: edit a track's tags, with recent edits and Undo

**What to build:** Clicking a track row opens a modal with every tag as an input; Save runs the edit
engine with its PID prompt; Pending moves and edit history (with Undo) become visible.

**Blocked by:** 16 (Shared floating preview player), 19 (The Library edit engine)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: stories 19–21, 27. Decisions: ticket 06 points 4, 6; ticket 04 points 1, 4, 5.

## Agent Brief

**Summary:** The single-track editing UI on top of issue 19.

**Desired behavior:**
- **Modal** (opened from a track row): every tag Bears writes is an input straight away: title,
  artist, Separate artists (typed with `; `), album, album artist, Separate album artists, track,
  disc, year, genre, MusicBrainz ids. Changed fields are marked; Save shows the count ("Save 2
  changes") and is disabled until something changes; Cancel, Esc and clicking outside close it
  (asking first if there are unsaved changes). Below the fields: file path, format, bitrate,
  length. Play button (issue 16 player). Footer: placeholders for Move to album (21), Send to audio
  editor (32), Redownload (30) render only once those issues land.
- **Live preview**: as fields change, the modal asks the engine's preview and shows "will move to
  `…`" and, when album/album artist/year change, "this track leaves *<album>* and becomes its own
  album" inline.
- **Save**: verdict "doesn't change" saves at once; otherwise a confirmation with the backend's
  message. Errors (write failure, clash, first scan running, Pending move) shown in the modal.
- **Pending move** badge on the track row ("Moving after Navidrome scan"), table flag and the
  "Pending moves" chip; the modal is read-only while its track has a Pending move.
- **Recent edits**: a "Recent edits" panel on the Library page (newest first, 50) with label, time,
  outcome ("not moved: changed outside Bears" etc.) and Undo; Undo refusal reasons shown.

**Key interfaces:** `GET/PATCH /api/library/tracks/{id}` (PATCH = preview with `dry_run`, apply
with confirmation), `GET /api/library/edits`, `POST /api/library/edits/{id}/undo`.

**Acceptance criteria:**
- [x] HTTP-seam tests: title edit saves with no confirmation; album edit needs confirmation and
      returns the backend message; a path change becomes a Pending move
- [x] Smoke check: open a track, change the title, save, see it in the row and in Recent edits,
      Undo it
- [x] The full pre-commit hook passes

**Out of scope:** album-wide edits (22), Move to album (21).
