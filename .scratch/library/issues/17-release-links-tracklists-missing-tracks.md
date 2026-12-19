# 17: Release links, cached tracklists and Missing tracks

**What to build:** Albums whose files name a MusicBrainz release are linked; a linked album's
Release tracklist is fetched when the album first opens and cached; the album view shows Missing
tracks as greyed rows and the table shows `12/14`. Also the core tracklist clients and the
track-fits-Release matcher later issues reuse.

**Blocked by:** 15 (The album table)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: stories 6–7, 12. Decisions: ticket 01 (sources), ticket 02 points 1, 6, ticket 06 points
1, 3, ticket 10 points 8–10.

## Agent Brief

**Summary:** Store Release links and cached tracklists in core, show Missing tracks.

**Current behavior:**
- `core/metadata_apis/musicbrainz.py` has `lookup_recording`, `search_releases`,
  `search_recordings`; no release lookup by MBID. `core/metadata_apis/deezer.py` has
  `get_playlist`, `search_album`, `search_track`; no album tracklist.
- Research (ticket 01; full notes on branch `research/release-tracklist-sources`,
  `docs/research/release-tracklist-sources.md`): MusicBrainz `release/<MBID>?inc=recordings+isrcs`
  gives disc/track numbers, lengths, recording ids, ISRCs (add `media`, and the release track ids);
  Deezer `album/<id>/tracks?limit=200` gives the full tracklist with ISRCs (default page is 25).
  Both go through `bears.core.http`, which already paces each service.

**Desired behavior:**
- **Release link** (core table, one per album): source (`musicbrainz`/`deezer`), release id,
  origin (`tags` or `hand`). When an album's files carry `musicbrainz_albumid`, the scan sets the
  link from the tags and it cannot be overridden (tags win). If the tags' release id changes
  outside Bears, the link follows and the cached tracklist is cleared. A hand link (issue 18) on
  an album renamed outside Bears follows the rename when every track of the old album now forms
  exactly one new album; it is dropped on a split or merge. Deleting an album deletes its link and
  tracklist.
- **Cached tracklist** (core table): the Release's title, date, status and type (MusicBrainz
  release group type via `inc=release-groups`; Deezer `record_type`), and per release track: disc, position, title, artist, length,
  recording id, ISRC, release track id. Fetched lazily the first time a linked album is expanded
  (spinner in the tracklist area), then served from the cache. "Refresh Release" on the album's
  Release line refetches.
- **Matcher** (core, pure): which Library tracks are which release tracks: MusicBrainz release
  track id, then recording id, then ISRC, then position + normalised title + length within ±3 s.
  Unmatched release tracks are **Missing tracks**. Reused by issues 29, 31, 33.
- **Screen**: the expanded album's Release line shows source + title (+ Refresh Release), or "No
  Release linked" with "Find Release" (wired up in 18). Missing tracks are greyed, dashed rows in
  their disc/track-number place. The table's tracks column shows `have/total` for albums with a
  cached tracklist, in the warning color when tracks are missing; a plain count otherwise (blank,
  never "0 missing", when nothing is cached). Release source column filled. Chips: Has Missing
  tracks, No Release linked.
- A failed fetch shows "Couldn't load the Release (retry)" in the tracklist area; the album's own
  tracks still show.

**Key interfaces:** `musicbrainz.lookup_release(mbid)`, `deezer.get_album_tracks(id)`;
`bears.core.library` link/tracklist accessors; matcher `match_tracks(library_tracks, release_tracks)`.

**Acceptance criteria:**
- [ ] Wire tests (`tests/http_wire.py`) for the two new clients, including Deezer paging past 25
- [ ] A fixture album tagged with `musicbrainz_albumid` is linked after a scan; expanding it fetches
      once, a second expand doesn't refetch
- [ ] Missing tracks: a 14-track Release with 12 matching files shows 2 Missing rows in place and
      `12/14`
- [ ] Matcher unit-level tests through the core API: each matching rule, ±3 s boundary
- [ ] Outside change of release id clears the cache; outside album rename keeps a hand link
- [ ] The full pre-commit hook passes

**Out of scope:** linking by hand (18), writing the Release to files (24), Link all (33).
