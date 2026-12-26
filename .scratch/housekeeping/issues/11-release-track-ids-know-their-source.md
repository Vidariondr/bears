# 11: A Release track's ids say which service they come from

**What's wrong:** `bears.core.library.releases` keeps a MusicBrainz release track id and a
Deezer track id in the same plain `str` field. MusicBrainz tracklists set
`release_track_id=track.get("id")` (`releases.py:105`) and Deezer ones set
`release_track_id=str(t["id"])` (`releases.py:140`), so any code that writes
`musicbrainz_releasetrackid` from it has to remember to check the source first. Album-review's
Accept album didn't, and wrote Deezer ids into the MusicBrainz tag until the code review caught
it (fixed in `album_review.release_tags`, 7fb206e). A typed id (a `MusicBrainzId` NewType, or
an id that carries its source) would let the type-check catch the next one.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage
