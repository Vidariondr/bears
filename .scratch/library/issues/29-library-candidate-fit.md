# 29: Library Candidate: an Incoming track fits a linked album

**What to build:** When an Incoming track's recording is on a linked Library album's Release, the
importer adds a Library Candidate "Into *Discovery* (your Library)" sorted on top, saying whether
it fills a Missing track or duplicates one, and tagging the track so it joins that album.

**Blocked by:** 17 (Release links, cached tracklists and Missing tracks), 28 (Existing album comes
from the Library)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: stories 32–33. Decision: ticket 03 points 2–6, 8 (term **Library Candidate**). Scenario:
"One More Time" arrives as the 2000 single; *Discovery* is in the Library and linked.

## Agent Brief

**Summary:** The Library becomes a Candidate source; fit is computed each time a row is served.

**Desired behavior:**
- **Fit**: for each Candidate of the row (and for a no-match row, the file's own tags), find linked
  Library albums whose cached tracklist contains its recording: MusicBrainz recording id, then
  ISRC, then normalised title + length within ±3 s (the issue 17 matcher). Title-only fits are
  shown weaker ("probably fits"). An unlinked album never fits, and only albums with a cached tracklist are
  considered (no network calls while serving a row). ISRC comes from the Incoming file's own tags
  (`TrackTags.isrc`, issue 13) or from a Candidate whose source gives one (add an optional `isrc`
  to `TrackCandidate`; MusicBrainz Candidates can fill it, others may leave it empty).
- **Two cases**: fills a Missing track ("Fills track 1 of *Discovery*"), or duplicate ("Already in
  your Library as *Discovery* track 1"), pointing at Reject or Replace (Replace runs the existing
  replace flow with its PID warning). A duplicate never blocks Accept.
- **Candidate**: one Library Candidate per fitting album, no cap, source `library`, with a stable id
  (issue 27) derived from album + release track so it stays the same across serves. Sorted above
  every other Candidate: Missing-track fills first, then plain Album before compilation (the
  cached Release's type, issue 17), then earliest date. Manual search results keep their append order below.
- **Tags it writes**: album-level fields (album, album artist + Separate album artists, year,
  `musicbrainz_albumid`) copied from the album's existing files; disc, track number and release
  track id from the cached tracklist; recording-level fields (title, artist + Separate artists,
  recording id) from the matched Candidate (or the file's tags for a no-match
  row). Cover follows the album (existing cover logic for an Existing album).
- Accepting it is an ordinary Accept (lands in the same album PID; issue 14 registers it; the
  Missing track disappears).
- Works with the library module disabled, for albums linked from tags (ticket 03 point 8).

**Acceptance criteria:**
- [x] HTTP-seam test of the scenario: a linked *Discovery* (fixture tracklist, track 1 missing), an
      Incoming single Candidate with the same recording id → a Library Candidate on top that fills
      track 1; accepting it writes *Discovery*'s album fields and track 1, and the album then shows
      no Missing track
- [x] Duplicate case labelled and Accept still allowed; ISRC-only and title-only fits; the ±3 s
      boundary; an unlinked album never fits
- [x] A no-match row gets a Library Candidate from its own tags
- [x] Ordering: fills before duplicates, Album before compilation
- [x] The full pre-commit hook passes

**Out of scope:** requested files' pinned Candidates (31).
