# 13: The MusicBrainz live shape test requires a date Bears treats as optional

**What's wrong:** `scripts/manual-env check`'s live tests failed on 2026-12-28 (merging launch 05,
`23e4c4a`) with one failure: `test_service_still_sends_what_bears_reads[musicbrainz/search_recordings]`,
`missing_fields` returned `['releases.0.date']`. The real recording-search reply's first Release
had no `date`.

The shape lists `"releases.0.date"` among the fields Bears reads
(`backend/bears/tests/service_shapes.py:30`, in `_RECORDING_SEARCH`), but Bears already treats it as
optional: `backend/bears/modules/importer/candidate_sources.py:243` reads
`date=release.get("date") or ""`, and line 266 sorts dateless Releases last. So the test is
stricter than the code, and fails whenever MusicBrainz's first Release for the searched recording
has no date. Nothing in launch 02 or 05 touches this path.

In the same run, 3 MusicBrainz live tests skipped on a 503 from musicbrainz.org, so the failure
may come and go with the live data.

**Blocked by:** None

**Status:** needs-triage

**Category:** bug
