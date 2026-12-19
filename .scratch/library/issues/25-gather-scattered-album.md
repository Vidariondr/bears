# 25: Gather a Scattered album into one folder

**What to build:** "Gather into one folder" on a Scattered album: a preview of every move, then a
move-only, all-or-nothing edit to each track's layout path, with sidecars and cleanup.

**Blocked by:** 19 (The Library edit engine), 15 (The album table)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: story 25. Decision: ticket 08 (every point; terms **Scattered album**, **Gather**).

## Agent Brief

**Summary:** A path-only edit through the engine for every track of a Scattered album.

**Desired behavior** (ticket 08):
- Target: each track's full layout path (`render_library_path` with the configured template), as
  Accept computes it (reuse the shared layout tag mapping; the importer's `layout_tags` in
  `modules/importer/existing_album.py` builds the template's dict, so move it to core rather than
  copy it).
- Not offered when tracks' album or album artist tags differ ("edit the album first").
- No retag, so no PID prompt.
- Clashes (target exists) disable Gather and are listed; never overwrite or add a suffix.
- Sidecars named like the track (`Title.lrc`, any extension, same stem) move with it; a Folder
  cover moves in only if the target folder has none; folders left completely empty are deleted;
  everything else stays and is listed in the result. Never deletes non-audio files.
- Preview: "Move N tracks from M folders into `…`", each from → to, clashes, files staying behind.
- All-or-nothing (failed move → moved files go back), one Undo entry (moves back and recreates
  removed folders), one Navidrome scan.
- Disabled while the album has a Pending move ("waiting for the Navidrome scan").

**Acceptance criteria:**
- [x] HTTP-seam tests: two folders gathered into the template path with `.lrc` sidecars and the
      empty folder removed; a clash blocks; a non-audio file stays and is listed; Undo restores
      every path and the removed folder
- [x] A Scattered two-disc album (disc 1 in `A/`, disc 2 in `B/`) with the default flat template
      (`{album_artist}/{album}/{track:02d} - {title}.{ext}`) ends up in one folder; Gather isn't
      offered on an album that isn't Scattered
- [x] The full pre-commit hook passes

**Out of scope:** moving whole-but-misplaced albums; re-layout after a template change.
