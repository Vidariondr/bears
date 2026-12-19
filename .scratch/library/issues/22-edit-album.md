# 22: Edit album (album-wide fields)

**What to build:** "Edit album" on the expanded album: album, album artist (+ Separate album
artists) and year, applied to every track or none, with the PID prompt and two-step
moves.

**Blocked by:** 20 (Track modal)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: story 22. Decisions: ticket 04 points 3–4.

## Agent Brief

**Summary:** An album-wide edit through the engine, plus the manual check of where the album's
star lands.

**Desired behavior:**
- A small form like the track modal with the album-level fields: album, album artist, Separate album artists, year (values that differ across tracks
  shown as "(mixed)" and left alone unless typed in).
- One edit for all tracks: all-or-nothing, one PID prompt ("the album's star moves to the new
  album" unless `musicbrainz_albumid` keeps the album PID), every track that changes path becomes
  a Pending move, one Undo entry, one Navidrome scan.
- `musicbrainz_albumid` is not editable here (Write Release to files, issue 24).

**Acceptance criteria:**
- [ ] HTTP-seam test: renaming an album retags every track, prompts, and creates Pending moves;
      failure mid-way leaves no track changed (engine test covers the mechanism; here one
      end-to-end case)
- [ ] Manual test step (write it into the commit message's test notes for `/manual-test`): star an
      album in Navidrome, rename it in Bears, rescan; record where the star landed with
      `scripts/manual-env navidrome` before/after. Expected: on the new album id. If it lands
      nowhere, the prompt text is wrong: file a backlog issue with the evidence
- [ ] The full pre-commit hook passes

**Out of scope:** Rename artist across albums (26).
