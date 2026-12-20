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
