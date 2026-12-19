# 21: Move a track to another album

**What to build:** "Move to album" in the track modal: pick a Library album; the track takes that
album's album-level tags and moves (two-step) to its layout path.

**Blocked by:** 20 (Track modal)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: story 23. Decisions: ticket 04 point 1 ("Move to album is the same operation"), ticket
03 point 5 (which fields are album-level).

## Agent Brief

**Summary:** A track edit whose new album-level tags are copied from the target album.

**Desired behavior:**
- A picker searching Library albums (album, album artist, year, cover).
- Album-level fields copied from the target album's files: album, album artist + Separate album
  artists, year, `musicbrainz_albumid` (the album-level tags of ticket 03
  point 5). Recording-level fields stay. Track and disc number: from the target's cached Release
  tracklist when the track matches a Missing track there (issue 17 matcher); otherwise kept, with
  a warning when that number is taken in the target album.
- Goes through the engine's preview: PID prompt (the track leaves its album), "will move to `…`",
  clash blocks.
- The track's release track id is cleared unless the tracklist supplied one.

**Acceptance criteria:**
- [ ] HTTP-seam test: moving a single's track into a linked album fills its Missing track (number
      from the tracklist) and becomes a Pending move; moving into an unlinked album keeps its number
      and warns when taken
- [ ] The full pre-commit hook passes

**Out of scope:** moving many tracks at once.
