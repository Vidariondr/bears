# 38: A value kept from the file isn't used for the library path ("00 - Title.mp3")

**What's wrong:** Accept builds the library path from the picked Candidate's tags only. When the
Candidate has no track number (or year, disc…) and Accept keeps the file's own value (issue 30:
the tag comparison now says "7 · kept"), the file is tagged track 7 but lands at
`Pixies/Doolittle/00 - Wave of Mutilation.mp3`. The path and the tags disagree, and the "kept"
marker promises a value the path doesn't use.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Found while building issue 30 (branch `backlog`, 2026-12-20): the new HTTP-seam test in
`backend/bears/tests/modules/importer/test_accept_history_http.py` accepts a file tagged track 7 with a
Candidate that has no track number; the file is written with track 7 but placed at
`Pixies/Doolittle/00 - Wave of Mutilation.mp3`.

Questions for triage:
- Should the path be rendered from the tags the file will end up with (Candidate + kept file
  values), the same view `final_tags` now records after Accept?
- Which other places render the path from the Candidate alone (the library-path preview, the
  Existing album "Track N is already taken" check, the PID check before Replace) and must agree?

## Comments

- 2026-12-21, `/manual-test` of the backlog run (commits `4d0c75e..ada752f`, loaded `ada752f`),
  regression case "Accept": open **D** (Komiku – Le Grand Village), pick the AcoustID Candidate,
  Accept. Expected: the file at `Komiku/It's time for adventure !/02 - Le Grand Village.mp3` (or
  the Candidate's album title). The user's note, verbatim:

  > Result: fail
  > Notes: it's being saved as 00 - Le Grand Village, even though tracknumber is 2

  Evidence (a later run, same commit): the file says track 2, and its AcoustID Candidate (no
  release id, MusicBrainz was answering 503 that session) and its "Into *It's time for
  adventure*" Library Candidate (issue 01: same name, another release) have no track number, so
  the path preview already says `00`:

  ```
  $ scripts/manual-env tags .manual-env/import/Komiku_-_02_-_Le_Grand_Village.mp3  -> track 2, year 2016
  $ scripts/manual-env pending Komiku
    0  acoustid+musicbrainz  Le Grand Village  Komiku  It's time for adventure    Komiku  -  -
    1  library               Le Grand Village  Komiku  It's time for adventure    Komiku  -  145108bc-…
    2  tags-only             Le Grand Village  Komiku  It's time for adventure !  Komiku  2  -
  $ POST /api/importer/pending/{id}/library-target {}
    "target_path": "/data/library/Komiku/It's time for adventure/00 - Le Grand Village.mp3"
  ```

  The regression case "Accept" fails until this is fixed (it also expects a release on the
  AcoustID Candidate; that one had none in this run, likely MusicBrainz being busy).
