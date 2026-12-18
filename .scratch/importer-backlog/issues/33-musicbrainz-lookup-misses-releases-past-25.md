# 33: An identified track gets at most 25 Release Candidates from MusicBrainz

**What's wrong:** When AcoustID identifies a track, Bears looks up its MusicBrainz recording
with `inc=releases` (`lookup_recording` in `backend/bears/core/metadata_apis/musicbrainz.py`).
MusicBrainz caps the releases embedded in that response at 25. A recording on more Releases
loses the rest, so the right Release (the album the user owns, say) may never appear as a
Candidate. One recording on 47 Releases came back with 25.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Found by the Library map's research ticket "Which Candidate sources return a Release's full
tracklist" (`.scratch/library/issues/01-release-tracklist-sources.md`; full findings in
`docs/research/release-tracklist-sources.md` on branch `research/release-tracklist-sources`).
The research says the complete list comes from browsing instead: `release?recording=<MBID>`,
in pages of up to 100, with the same `inc` for media and release groups. Each extra page is
another request under MusicBrainz's 1 request/second limit.
