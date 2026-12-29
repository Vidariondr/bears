# Spec: Discovery, slice 1 — ListenBrainz Playlists

Status: resolved (implemented 2026-12-22)

## Problem Statement

Discovery is a stub (`frontend/src/modules/discovery/index.tsx` renders the generic
`ModulePage`; `backend/bears/modules/discovery/router.py` has only `/status`). The user wants
the playlists ListenBrainz makes for them in Bears. They want to see which tracks they already
have, preview the rest, and pick tracks to download.

ListenBrainz builds those playlists from the plays Navidrome scrobbles to it. Bears adds no
recommending of its own.

Later slices, each to be grilled on its own: Deezer playlists (bulk download, saved as m3u)
and "popular right now" charts. They add rows to the same home and reuse the Playlist page.

## Solution

Discovery is a home page with one row of **Playlist** cards per **Playlist series**
(GLOSSARY.md): Weekly Exploration, Weekly Jams, Daily Jams. Bears checks ListenBrainz daily and
on Refresh, and keeps every Playlist it has seen until the user deletes it, so the rows grow
over time. Opening a card shows the Playlist page:
- a track table with a preview button per track and an "In Library" mark;
- once a downloader exists, checkboxes and a "Download N tracks" bar. Each ticked track
  becomes a **Download request**.

Layout: variant A ("Shelves") of the prototype on branch `prototype/discovery-ui`
(commit `62cf448`, `frontend/src/modules/discovery/prototype/VariantA.tsx` + `shared.tsx`).
The user picked it over B (two-pane inbox) and C (tabs + accordion) on 2026-12-22. Fold it
in by rewriting it, not by copying the prototype code.

## ListenBrainz facts (checked 2026-12-22 against the live API, user `rob`)

- `GET https://api.listenbrainz.org/1/user/{user}/playlists/createdfor?count=100` needs **no
  token** for public playlists (all of these are `"public": true`). Returns
  `{"count", "offset", "playlist_count", "playlists": [{"playlist": {...}}]}`. Each list entry
  has **no tracks** (`"track": []`).
- The series is
  `playlist.extension["https://musicbrainz.org/doc/jspf#playlist"].additional_metadata.algorithm_metadata.source_patch`:
  `"weekly-exploration"`, `"weekly-jams"`, `"daily-jams"`. Others seen and ignored:
  `top-discoveries-of-2025`, `top-missed-recordings-of-2025` (one per year), `lb-radio`, and
  old ones with no `source_patch`. Classify by `source_patch` only, never by title.
- ListenBrainz keeps **very few editions**. `rob` had 1 Daily Jams and 2 each of the weekly
  ones. Each has `additional_metadata.expires_at` **two weeks after `date`**
  (`"date": "2026-08-23T22:13:00…"`, `"expires_at": "2026-09-06T22:12:57…"`). Bears' own copy
  is the only history.
- `GET https://api.listenbrainz.org/1/playlist/{mbid}` returns the tracks (50 in both samples,
  Daily Jams included). One track:
  ```json
  {"album": "Singularity", "creator": "Jon Hopkins", "duration": 336000, "title": "Emerald Rush",
   "identifier": ["https://musicbrainz.org/recording/4b8ac19a-3333-4261-9f81-fe5efd5383a0"],
   "extension": {"https://musicbrainz.org/doc/jspf#track": {"additional_metadata": {
     "artists": [{"artist_credit_name": "Jon Hopkins", "artist_mbid": "0b0c…", "join_phrase": ""}],
     "caa_id": 22277661395, "caa_release_mbid": "2763165d-02a2-414f-a26c-0362cc537baf"}}}}
  ```
  `duration` is in ms. There is **no ISRC**. The recording MBID is the last path segment of
  `identifier[0]`. Cover: `caa_release_mbid` + `caa_id` (Cover Art Archive thumbnail
  `https://coverartarchive.org/release/{caa_release_mbid}/{caa_id}-250.jpg`).
- Playlist identity: the MBID at the end of `playlist.identifier`. Title format:
  `"Weekly Exploration for rob, week of 2026-08-24 Mon"`,
  `"Daily Jams for rob, 2026-12-16 Wed"`. Bears shows its own label from `date` and the series
  name, not the title.

## Decisions

- **Username only.** Settings gets a ListenBrainz username (`Setting` table via
  `core/settings_store.py`), no token. A token comes later, if something needs to write to
  ListenBrainz.
- **Stored Playlists are one user's** (decided 2026-12-22). Changing the username drops the old
  user's Playlists, their tracks and the deleted ones' MBIDs; the home shows none of them from
  the moment the new username is saved. The drop happens on the first check ListenBrainz
  answers for the new username (one it has no user for keeps them). Case doesn't count
  (`Rob` = `rob`), and clearing the username only hides them: setting the same one back brings
  them back. Download requests made from them go on.
- **Three series, a fixed list:** Weekly Exploration, Weekly Jams, Daily Jams. Yearly series are
  out of scope.
- **History is Bears' own.** Bears checks ListenBrainz once a day (a background job, like
  `scan_on_schedule`) and on a Refresh button. Each Playlist not seen before is stored once,
  with its tracks, and kept until deleted. The first check takes whatever ListenBrainz still
  lists. A Playlist already stored is never fetched again.
- **Delete is permanent.** Only on Weekly Exploration, Weekly Jams and Daily Jams Playlists
  (all three in this slice). It has a confirm ("can't be undone") but no Undo. Bears remembers
  the deleted Playlist's id, so a later check doesn't bring it back while ListenBrainz still
  lists it. Download requests made from it go on. Each row has "Delete opened" (with confirm):
  it deletes that series' opened Playlists.
- **Rows can be reordered and hidden** in an "Edit rows" mode on the Discovery page. The order
  and the hidden set are saved in Bears (`Setting`), not in the browser. A **hidden series is
  not checked**. Showing it again checks right away and takes whatever ListenBrainz still lists;
  the gap is accepted.
- **"New" mark**: a Playlist the user hasn't opened yet. It clears on first open (stored).
- **Card**: a 2×2 grid of the first four distinct track covers (the bear mark when there are
  fewer than 4), the date, and "50 tracks · 12 in Library".
- **In Library**: a track matches a Library track by recording MBID
  (`LibraryTrack.musicbrainz_trackid`) first, otherwise by artist + title normalised like
  `core/library/grouping._normalised` (NFKC, casefold, whitespace collapsed). Near-misses that
  must **not** match: "Song" vs "Song (Live)", "Song" vs "Song (Remix)", "Song" by A vs
  "Song" by B. Computed when the page is read, not stored, so a track that lands in the Library
  later shows as In Library. An In Library track's checkbox is disabled. Redownload stays a
  Library action.
- **Preview**: an In Library track plays its Library file through a Discovery endpoint that
  reads the core Library tables. It doesn't use the library module's `/tracks/{id}/audio`
  (module boundary: Discovery must work with the library module disabled). Any other track
  plays Deezer's 30-second clip, found at play time via `core/metadata_apis/deezer.search_track`
  (artist + title, picking the closest artist/title/duration match). Deezer's preview URLs are
  signed and expire, so they are never stored. No match: the row shows no play button after the
  lookup ("No preview found"). Playback uses the shared `FloatingPlayer`, so there is still only
  one player.
- **Picking only once a downloader exists.** While `downloads_available(queue)` is false,
  checkboxes, "Tick all not in Library" and the Download bar are hidden, matching how the
  Library hides Redownload. Ticks belong to the open Playlist page only. The sticky
  "Download N tracks" button is the confirmation (no dialog).
- **A Discovery Download request** is a third kind (GLOSSARY.md "Download request"): no
  `track_id`, no `album_key`. It carries the search text (`artist`, `title`, `album`,
  `duration` in seconds) plus the **recording MBID**. The importer already treats such a request
  as a plain Incoming track and closes it on Accept/Reject
  (`importer/requested_files.py:120-135`: `requested_candidate` returns None when neither
  target is set). Using the MBID to rank Candidates is importer backlog issue 40, not this spec.
- **Request state on rows**: requested / arrived ("Waiting in import") / failed, the same as the
  Library's rows. A track with an open request (requested or arrived) can't be ticked again.
  This holds in every Playlist where the same track appears: same recording MBID, otherwise the
  same normalised artist + title.
- **Empty state**: with no username set, the page shows one message linking to Settings, and a
  hint to turn on ListenBrainz scrobbling in Navidrome.
- **Copy**: "Playlist" is a UI label. "Playlist series" and "Download request" are not
  (`scripts/check-glossary-copy`). Card and row text say "playlist(s)", "tracks", "In Library".

## Out of scope

Deezer playlists and m3u export, charts / "popular", ListenBrainz's raw recommendations, yearly
series, writing anything back to ListenBrainz, the downloader itself, and the importer using
the recording MBID (backlog 40).

## Testing

- Backend: ListenBrainz calls go through `bears.core.http` and are faked with
  `tests/http_wire.py`. Record the two sample responses above into `tests/fixtures/http/` and add
  `-m live` checks against the real API for the two endpoints.
- Smoke check (`backend/bears/tests/smoke/`): the smoke server gets a fake ListenBrainz with a
  username set. Each issue that adds UI adds its checks (rows render, open a Playlist, play a
  preview with only one player, delete, edit rows). "Downloader present" is faked by registering
  a no-op `download.request` handler in the smoke server, for the picking checks.
- Frontend unit tests only for pure logic (labels, counts), per CLAUDE.md.
