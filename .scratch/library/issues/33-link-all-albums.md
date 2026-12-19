# 33: Link all albums: Proposed Releases confirmed in bulk

**What to build:** A user-started "Link all albums" job that proposes a Release for every unlinked
album it is confident about, and a "Release proposed" filter on the album table where the user
confirms proposals in bulk.

**Blocked by:** 18 (Link Release by hand)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: stories 16–17. Decision: ticket 11 (every point; term **Proposed Release**).

## Agent Brief

**Summary:** A long, resumable job writing Proposed Releases, and the review UI that turns them into
links.

**Desired behavior** (ticket 11):
- **Start**: "Link all albums" (Library page, near Rescan). Runs in its own job lane (issue 13), one
  at a time; progress "albums done / total" on the Library page; cancellable; resumes after a
  restart. Proposals are saved per album as found; the review works while it runs.
- **Which albums**: no link at all (no tag id, no database link). Albums already tried without a
  confident result are remembered and skipped, unless started with "Retry skipped".
- **Per album**: MusicBrainz first: fielded search (as issue 18), look up the tracklists of at most
  5 results with at least as many tracks as the album's files (issue 17 client); then Deezer the
  same way only when MusicBrainz has no confident match. Calls go through `bears.core.http` pacing
  as background calls (≈6 s/album on MusicBrainz).
- **Confident** = every file matches a release track at the same disc/track number, title equal
  after normalisation, length within ±3 s (the issue 17 matcher in strict positional mode). Extra
  release tracks are fine (Missing tracks). Among fitting Releases: fewest tracks wins; if the rest
  have the same recordings, pick Official, then the year matching the files' date tag, then the
  earliest, and mark "1 of N identical editions"; if they differ in recordings, the album is
  ambiguous (stored with its candidate results for hand linking).
- **Proposed Release** (core table): album, source, release id, confident/ambiguous, identical
  editions count, Missing tracks it would add, search results for ambiguous ones.
- **Review**: chip "Release proposed" with count. Rows: checkbox (confident pre-checked), the
  Proposed Release (+ "1 of N identical editions"), "+N Missing tracks". Expanding shows the
  Release's tracklist next to the files (issue 18's preview). Ambiguous rows: "Choose…" opens Link
  Release starting from the stored results. One "Link checked" button stores the links (origin
  `hand`) and caches their tracklists. Confirmed rows stay as "Linked · Unlink" until the user
  leaves the page.
- **Stale**: a proposal is dropped when its album changes before confirmation (scan sees tracks
  added, removed or retagged; a Bears edit; a hand link).
- Linking is not an edit: no Undo, Unlink per album (issue 18).

**Acceptance criteria:**
- [ ] Wire-faked tests: a partial album (8 of 10 files) gets the standard edition, not the 14-track
      deluxe; two identical-tracklist Releases collapse to one with "1 of 2"; differing recordings
      → ambiguous; MusicBrainz no-match → Deezer tried; a tried album is skipped on the next run and
      retried with "Retry skipped"
- [ ] Cancel stops between albums; a restart resumes without redoing saved albums
- [ ] "Link checked" links only checked rows; a retag after proposing drops the proposal
- [ ] The full pre-commit hook passes

**Out of scope:** linking without the user's confirmation; iTunes.
