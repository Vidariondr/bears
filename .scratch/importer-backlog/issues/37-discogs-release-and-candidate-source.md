# 37: Discogs as a Release source and a Candidate source

**What to build:** use Discogs for metadata as well as covers. As a **Release source**, a Library
album could link to a Discogs Release and get its tracklist (Missing tracks, Library
Candidates) when MusicBrainz and Deezer don't have the release: obscure, vinyl-only, white-label
and regional editions. As a **Candidate source**, a text search ("artist title") could propose
Candidates from Discogs releases. Which of the two (or both) is still open.

**Blocked by:** None

**Status:** needs-triage

Split off from issue 12's triage (2026-12-20). Grill it before writing a brief. What's known:

- Every Discogs call needs the token (401 without it, checked 2026-12-20; issue 12's Comments).
  The authenticated limit is 60 requests per minute (documented, not measured).
- Discogs searches releases, not tracks, so a Candidate costs a search plus a release request
  per hit. That reaches the rate limit much sooner than a cover search does.
- No MusicBrainz ids and no ISRCs. Library Candidate fit (recording id, then ISRC, then title +
  length within 3 s) falls back to title + length, and Discogs often has no track durations.
- Vinyl positions (`A1`, `B2`, `C1`) need mapping to disc and track numbers. Some have
  sub-tracks or heading rows in the tracklist.
- Artist names carry a disambiguation suffix (`Nirvana (2)`) and a `*` for a name variation;
  neither may reach the tags.
- Navidrome PID: unaffected unless Bears writes a Discogs id tag (e.g. `discogs_release_id`)
  *and* the user's `PID.Album`/`PID.Track` config uses it. `bears.core.pid` already parses such a
  config.
- Release sources today: `musicbrainz` and `deezer` (the Library's Release links). A third
  source touches the release link storage, tracklist caching, Link all and the Release picker.

Open questions:
- Release source, Candidate source, or both? Which comes first?
- Should Link all try Discogs, or only a hand-picked link?
- Write a Discogs id tag on Accept or Write Release to files, or never?
- Masters (Discogs' grouping of editions) vs releases: what does a Release link point at?

## Comments

- 2026-12-20: Blocked by line cleared; issue 12 (Discogs client, `DISCOGS_TOKEN`, pacing) is resolved.
