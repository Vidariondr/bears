# Discogs as a metadata source

Bears uses Discogs for cover art only (Change cover's cover search, when `BEARS_DISCOGS_TOKEN` is set).
It doesn't use Discogs as a **Release source** (linking a Library album or an Incoming album to
a Discogs release and reading its tracklist) or as a **Candidate source** (proposing tags for a
single track from a Discogs search).

## Why this is out of scope

MusicBrainz and Deezer between them cover the albums Bears sees in practice. Discogs earns its
place only for releases neither lists (vinyl-only, white-label, small regional editions), and the
user hasn't met such an album yet. Against that small gain, Discogs data is the weakest Bears
would read:

- **No MusicBrainz ids and no ISRCs.** Matching a file to a Discogs track can only go by title
  and length (`docs/matching.md`), and Discogs often has no track durations, which leaves
  title alone.
- **Releases, not tracks.** A Candidate costs a search plus one release request per hit,
  against the authenticated limit of 60 requests per minute. A cover search costs one.
- **Tracklists need translating.** Vinyl positions (`A1`, `B2`, `C1`) have to become disc and
  track numbers, heading rows and index tracks with sub-tracks have to be handled, and artist
  names carry Discogs' own marks (`Nirvana (2)`, a trailing `*` for a name variation) that must
  never reach the tags.
- **A third Release source** touches Release link storage, tracklist caching, Find Release, Link
  all and the Incoming album's Release search.

What triage had settled before the request was dropped, in case it comes back: a Release source
only (never the Candidate source); hand-picked links only, never Link all; link a release, not a
master; never write a Discogs id tag (it could only change a Navidrome PID if the user's PID
config used it).

**Revisit when** an album the user wants in the Library is on Discogs and missing from both
MusicBrainz and Deezer.

## Prior requests

- importer-backlog 37: "Discogs as a Release source and a Candidate source" (dropped
  2026-12-25)
