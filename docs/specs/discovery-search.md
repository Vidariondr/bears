# Spec: Discovery, Search — find artists, albums and tracks on Deezer

Status: resolved (implemented, merged 2026-12-25, manual-tested; one bug: discovery-backlog 06)

## Problem Statement

Discovery only shows the Playlists ListenBrainz makes. The user can't go looking for a specific
track, album or artist they have in mind, browse it, and send its tracks to the downloader.
The Library filters only what is already in the music folder.

## Solution

A **Search** (GLOSSARY.md) box at the top of the Discovery page. It searches Deezer for
artists, albums and tracks, and leads to an artist page and an album page. Every track row
works like a Playlist row (preview, In Library, request state, ticks, the "Download N tracks"
bar), so ticked tracks become Discovery **Download requests**. No new menu item, nothing
stored.

## Decisions (grilled 2026-12-24)

- **Placement: inside Discovery.** The box sits at the top of Discovery on the home and on
  every Search page (results, artist, album), holding the current query. On the home the
  Playlist shelves sit below it. Running a search replaces the shelves with results; clearing
  the box, or Back, brings them back. Discovery disabled means no Search.
- **Catalogue: Deezer only** (`core/metadata_apis/deezer.py`, through `bears.core.http`). Not
  MusicBrainz (noisy, 1 req/s, no previews), not the Library.
- **Searching runs on Enter or the search button**, not as you type. One search costs three
  Deezer calls (artists, albums, tracks). The query lives in the URL (for example
  `/discovery/search?q=…`, `/discovery/artist/{deezerId}`, `/discovery/album/{deezerId}`), so
  Back and reload work. **Nothing is stored**: no history, no cache table.
- **Results: one box, grouped.** Sections **Artists**, **Albums**, **Tracks**, a few of each,
  each with "Show more". A group with no hits is left out.
- **Artist page:** **Top songs** first: Deezer's top 10, in Playlist rows, no "Show more". Then
  the discography, newest first, grouped **Albums** / **EPs** / **Singles** (Deezer
  `record_type` `album` / `ep` / `single`). `compile` is left out. Cards open the album page.
- **Album page:** cover, title, artist, year, "N of M in Library" (counted from its rows), and
  the tracklist in Playlist rows. "Tick all not in Library" plus the sticky "Download N tracks"
  bar is how a whole album is downloaded. There is no album-level download action: it makes one
  Download request per track, like a Playlist.
- **Track rows reuse the Playlist rows as they are:** preview button, "In Library" mark (checkbox
  disabled), request state (requested / waiting in import / failed, and none can be ticked again
  while a request is open), ticks, and the sticky bar. Picking is hidden while
  `downloads_available(queue)` is false, as on the Playlist page. Ticks belong to the open page
  only.
- **In Library for track rows**: the Playlist rule without the MBID step. Deezer gives no
  recording MBID, so matching uses only the normalised artist + title
  (`core/library/same_track.match_key`), with the same near-misses that must not match.
- **In Library for cards** (a cheap check, no per-album Deezer call): an album card is marked
  when the Library has an album with the same album artist + album title, normalised the same
  way; an artist card is marked when the Library has that album artist. Known gap, accepted:
  a differently titled edition ("Doolittle" vs "Doolittle (Remastered)") isn't marked.
- **The Download request** is the existing Discovery kind (no `track_id`, no `album_key`):
  artist, title, album and duration (seconds) as search text, `match_key` set, `recording_id`
  NULL. `album` is the album the row was found under (the album page) or Deezer's album of the
  track (track results, Top songs). **No MBID lookup** (ISRC → MusicBrainz) in this slice.
- **Preview:** an In Library row plays the Library file through Discovery's existing endpoint.
  Any other row plays Deezer's clip. Search rows know their Deezer track id, so the preview is
  fetched by id at play time (`GET /track/{id}`), not by an artist + title search. Preview URLs
  are signed and expire, so they are never stored. Still one `FloatingPlayer`.
- **Links:** artist and album names on Search rows and cards link to their artist and album
  pages. Playlist rows get no links (ListenBrainz tracks have no Deezer id).
- **Empty and error states:** no hits at all shows "Nothing found for 'xyz'." Deezer unreachable
  shows "Couldn't reach Deezer" with a **Try again** button in place of results.
- **Copy:** "Search" is a UI label; the placeholder reads "Search artists, albums, tracks".
  "Download request" stays internal (`scripts/check-glossary-copy`).

## Layout (prototyped 2026-12-24)

Variant A ("Pages") of the prototype on branch `prototype/discovery-search` (commit `2b720aa`,
`frontend/src/modules/discovery/prototype-search/VariantA.tsx` + `shared.tsx` + `data.ts`; run
it with `pnpm dev` on that branch, `/discovery?variant=A&q=pixies`). The user picked it over
B ("Columns": Artists | Albums | Tracks side by side) and C ("Expand in place": inline rows with
one basket of ticks across albums) on 2026-12-24. Fold it in by rewriting it, not by copying
the prototype code (it fakes In Library and Download and calls Deezer from the browser).

- **Results:** **Artists** as round pictures, then **Albums** as cover cards, each a
  horizontally scrolling row of 6 that "Show more" turns into a wrapping grid of all results;
  then **Tracks**, 8 rows, "Show more" for the rest. "In Library" sits under a card's name.
- **Artist page:** "← Back", a header (round picture, name, release count, In Library), **Top
  songs** (10 rows, no artist column), then **Albums**, **EPs**,
  **Singles** as wrapping grids of cards (year under the title).
- **Album page:** "← Back", the header (cover, record type, title, artist link, year, "N of M in
  Library"), "Tick all not in Library", numbered rows without the album column.
- **The Playlist shelves** stay on the Discovery home under the box; a search shows results in
  their place, and clearing the box or Back brings them back.
- **Discography order** is Deezer's, newest first, as is: remasters dated by their reissue year
  and live releases sit among the albums (decided 2026-12-24, revisit after real use).
- **The same song on several rows** (same normalised artist + title, for example "Here Comes
  Your Man" on *Doolittle* and on *Death to the Pixies* in one result list): a tick or open
  request on one copy disables the others' checkboxes on the page, and they show the same
  request state.

## Deezer facts (checked 2026-12-24 against the live API, no key)

- `GET /search/artist?q=pixies&limit=2` → `{"data": [...], "total": 300, "next": …}`. The first
  hit is `652 Pixies` (`nb_album` 49), the second `743 Blur`. So results are ranked loosely, and
  an artist search for one name returns others. Fields: `id, name, nb_album, nb_fan,
  picture_{small,medium,big,xl}, link, tracklist, type`.
- `GET /search/album?q=doolittle&limit=1` → `106387 Doolittle`, `record_type: album`,
  `nb_tracks: 15`, `artist.name: Pixies` (total 247).
- `GET /search/track?q=pixies%20debaser&limit=1` → fields include `id, title, title_short,
  title_version, duration, isrc, preview, rank, album, artist`.
- `GET /artist/652/albums?limit=100` → `total: 49`, no `next`; `record_type` counts
  `album: 26, single: 19, ep: 4` (no `compile` for this artist). Fields: `id, title,
  record_type, release_date, cover_*, fans, explicit_lyrics, link, tracklist`. Sort by
  `release_date` ourselves; follow `next` when an artist has more than one page.
- `GET /artist/652/top?limit=10` → 10 tracks (`total: 98`), first "Where Is My Mind?" on
  "Death to the Pixies". Same track fields as search, plus `contributors`; no `isrc`.
- `GET /album/106387` → `title Doolittle, release_date 1989-04-17, record_type album,
  nb_tracks 15`, with all 15 under `tracks.data`. Those embedded tracks have **no**
  `track_position`, `disk_number` or `isrc`: list order is the album order, and a multi-disc
  album shows as one list.

## Out of scope

Searching MusicBrainz or the Library; search-as-you-type; search history or saved searches;
Deezer compilations on artist pages; an album-level download action; looking up recording
MBIDs from ISRCs; links from Playlist rows into Search; a Live group or folding Deezer's editions
(remaster/deluxe) into one card; Deezer playlists and charts (later Discovery slices).

## Testing

- Backend: Deezer calls go through `bears.core.http`, faked with `tests/http_wire.py`. Record
  the responses above into `tests/fixtures/http/` and add `-m live` checks for the search,
  artist-albums, artist-top and album endpoints. In Library card matching gets unit tests with
  the near-misses.
- Smoke check: a fake Deezer in the smoke server. Search, open an artist (Top songs +
  discography), open an album, play a preview (one player), tick and download with the no-op
  `download.request` handler, plus the "Couldn't reach Deezer" state.
- Frontend unit tests only for pure logic (grouping by `record_type`, "N of M", URL ↔ query).
