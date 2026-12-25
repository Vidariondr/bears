# 02: An Incoming album offers its Releases and shows each file on its track

**What to build:** clicking an Incoming album's heading opens the **album panel**: the band
(cover placeholder until 06, album name, album artist, "N files from `<folder>/`") and two
columns, **Release** (album Candidates, a search box) and **Tracks** (the chosen Release's
tracklist with each file placed on its track, Missing tracks greyed, a **Not on this Release**
box). Read-only in this ticket: no placing by hand, no Accept album (03). Spec:
`.scratch/album-review/spec.md` (Decisions "Matching", "Files and tracks that don't line up",
"While members are matching"; Layout "The album panel", "Artist credits"). Layout: the
prototype's `VariantA.tsx` `Panel` (branch `prototype/incoming-album`, commit `6b9273b`, `/importer?variant=D`);
rewrite, don't copy.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] The Library's Find Release search (`bears.modules.library.release_search`: fielded
      MusicBrainz + Deezer search, ranking, a failing source named in `failed`) moves into
      `bears.core` and both modules use it (module boundary rule). Its existing tests move
      with it and still pass.
- [ ] Album Candidates, one per Release: the Releases the members' own Candidates name, ranked
      by how many members they hold, then earliest date; then the search for the members'
      mostly shared album artist + album; then "Into *X* (your Library)" when the files fit
      an Existing album (linked albums by their cached tracklists, as Library Candidates do).
      Each says "N of M files". The top one is chosen; the manual search box searches for
      another Release.
- [ ] Choosing one fetches its tracklist (`bears.core.library.releases.fetch_tracklist`) and
      places each member by `bears.core.library.matching.match_tracks` (release track id,
      recording id, ISRC, title + length within 3 s).
- [ ] Near-misses in the tests next to the matches: a live version 27 s longer doesn't place;
      "Vol. 1" vs "Vol. 2"; a compilation holding 6 of 14 ranks below the album holding 13 of
      14. Run the ranking on a few real album folders (ask the user for some, as
      `docs/matching.md` asks) and quote each hit and miss in this file when done.
- [ ] The tracklist: per Release track its number (disc-number when there are discs), title,
      its artist credit when it isn't the album artist, length, and its file under it; Missing
      for none; a file on no track under **Not on this Release**; two files on one track both
      flagged.
- [ ] Artist credits are written once with each artist Navidrome will create highlighted
      inside them (the source's Separate artists, else `BEARS_NAVIDROME_ARTIST_SPLIT`), with
      the tooltip "N artists in Navidrome: …". The credit-splitting is pure logic with a
      Vitest test.
- [ ] Album Candidates are recomputed when a member finishes matching or joins; while some
      match, the panel says "Matching 8 of 12 files".
- [ ] A Release whose tracklist can't be fetched says so in the Tracks column and leaves the
      others choosable.
- [ ] Recorded fixtures in `tests/fixtures/http/` for the moved search and the tracklists,
      faked with `tests/http_wire.py`.
- [ ] The full pre-commit hook passes.
