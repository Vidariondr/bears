# 28: Existing album comes from the Library

**What to build:** The importer decides a Candidate's Existing album from the Library tables (album
PID grouping) instead of looking at the folder the layout template would give it. The badge, the
album's track list and the "track number already taken" warning stay, read from the Library.

**Blocked by:** 13 (Core Library tables and the incremental Library scan), 27 (Stable Candidate ids)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: story 34. Decision: ticket 03 point 1.

## Agent Brief

**Summary:** Swap the folder-based Existing album lookup for a `bears.core.library` album-key
lookup.

**Current behavior:** `backend/bears/modules/importer/existing_album.py`: "where in the library a
Candidate's album folder would be, according to the configured layout template, and whether it
already exists"; functions `existing_album_dir`, `album_tracks(album_dir)` (reads the files in that
folder), `annotate_existing_album`, `track_number_taken`. Candidate fields
`fits_existing_album`, `existing_album_track_count`, `existing_album_tracks`, `track_number_taken`,
and the Existing album's Folder cover file name (`schemas.py` around lines 41–46). Computed when a
row is served.

**Desired behavior:**
- A Candidate is on an Existing album when the Library has an album with the same album key as the
  Candidate would get: its `musicbrainz_albumid` if it has one, else normalised album artist +
  album (`bears.core.library.album_key`, issue 13, the same function the scan uses).
- Track list and track count from the Library's tracks of that album; "track number taken" against
  them (disc + track).
- The Existing album's Folder cover: the cover of that album's folder in the Library (first folder
  for a Scattered album).
- Still computed when a row is served. Works when the library module is disabled (the tables are
  core).
- A Candidate whose album exists in the Library but in a different folder than its template path
  still counts (the folder no longer decides).
- The layout-template path stays what Accept uses to place the file (unchanged).

**Acceptance criteria:**
- [ ] HTTP-seam tests: an album in the Library under a non-template folder is found; a same-named
      album with a different `musicbrainz_albumid` is not; the track-number-taken warning comes
      from Library tracks
- [ ] Existing album tests that relied on folder layout are rewritten to the new rule (not
      deleted); the importer-backlog issue 29 case (Existing album split by MusicBrainz album id)
      still behaves as resolved there
- [ ] The full pre-commit hook passes

**Out of scope:** fit across Releases (29).
