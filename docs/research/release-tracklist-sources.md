# Release tracklist sources: MusicBrainz, Deezer, iTunes

Research for `.scratch/library/issues/01-release-tracklist-sources.md` (in git history since
the cut). Checked 2026-12-18.
Terms (Release, Candidate source, Missing track, Library) are from `GLOSSARY.md`.

Question: which Candidate sources can return a Release's full tracklist, looked up by which id
and under what limits; can each go from one track to the Releases containing it; and how well
can each find a Release from just artist + album name?

How this was checked: the MusicBrainz API wiki pages (fetched raw from `wiki.musicbrainz.org`,
since `musicbrainz.org/doc/...` sits behind a browser check), Apple's Search API page, and
live calls to all three APIs with a generic User-Agent. Deezer's reference pages
(`developers.deezer.com/api/*`) now ask you to log in before they show anything, so the Deezer
facts below come from **the API's own responses** and are marked "observed". Example data:
Radiohead, *OK Computer*.

## Summary table

| | MusicBrainz | Deezer | iTunes |
|---|---|---|---|
| Full tracklist call | `GET /ws/2/release/<release MBID>?inc=recordings+isrcs+artist-credits` | `GET /album/<deezer album id>/tracks?limit=200` | `GET /lookup?id=<collectionId>&entity=song&limit=200` |
| Other ids that find the Release | barcode, catno, disc id / TOC (`/discid/`), release-group MBID (browse) | UPC: `GET /album/upc:<upc>` (observed) | UPC: `GET /lookup?upc=<upc>&entity=song` |
| Track title, disc no., track no. | yes: `media[].position`, `tracks[].position` + `number` ("A4"), title | yes: `disk_number`, `track_position`, `title` (observed) | yes: `discNumber`, `discCount`, `trackNumber`, `trackCount`, `trackName` |
| Duration | `length` (ms), on track and recording | `duration` (s) (observed) | `trackTimeMillis` (ms) |
| Per-track ids | track MBID, recording MBID, ISRCs (with `inc=isrcs`) | Deezer track id, `isrc` (observed) | `trackId` only, **no ISRC** |
| Truncation gotcha | none on one Release's own tracks (27 tracks on 2 CDs came back whole) | default page 25 tracks; `album/<id>` embeds only 25, without ISRC or position (observed) | default 50 results; a 103-track album gave 51 rows without `limit` (observed) |
| Track → its Release(s) | recording MBID → **all** Releases (browse, paged); ISRC → recordings (then the same) | track id or `track/isrc:<isrc>` → **one** album (observed) | `lookup?id=<trackId>` → **one** `collectionId`; no ISRC lookup |
| Name-only search | `/ws/2/release?query=` Lucene, scored, fields like `tracks:` and `primarytype:` | `/search/album?q=artist:"…" album:"…"` (observed) | `/search?entity=album&attribute=albumTerm` |
| Auth | none for reads; meaningful User-Agent required | none for public data (observed) | none |
| Rate limit | 1 req/s average per IP, 503 when over | 50 req / 5 s (per Bears' `core/http.py`; docs gated) | "approximately 20 calls per minute" (Search API) |

## MusicBrainz

**Tracklist.** A release lookup with `inc=recordings` returns `media[]`, each with its
`tracks[]` (track MBID, `position`, `number`, `title`, `length`, and the linked `recording`).
`isrcs` adds the recording's ISRCs and `artist-credits` adds per-track credits
([MusicBrainz API, Lookups](https://musicbrainz.org/doc/MusicBrainz_API#Lookups); the
`inc=` "affect subqueries" list). Observed: release `52709206-…` (OK Computer, 1997 CD) gives
track 1 "Airbag", 284400 ms, recording `4a7fea2e-…`, ISRCs `GBAYE9701274` and `GBBKS1700107`.
The 2-CD 27-track edition `e8c3ff98-…` came back with all 27 tracks.

**Other ids.** Barcode and catalog number are search fields, not lookups. A disc id or a TOC
gives the matching Releases through `/ws/2/discid/<id>?toc=…`
([Non-MBID lookups](https://musicbrainz.org/doc/MusicBrainz_API#Non-MBID_lookups)).

**Track → Releases.**
- Recording MBID → Releases: `GET /ws/2/release?recording=<MBID>&inc=media`, a *browse*,
  paged with `limit` up to 100 and `offset`. Release browses also stop at about 500 tracks per
  page, so step `offset` by how many came back
  ([Browse](https://musicbrainz.org/doc/MusicBrainz_API#Browse)). Observed: recording
  `4a7fea2e-…` is on 47 Releases.
- **Gotcha that affects Bears today:** a *lookup* with `inc=releases` returns at most 25
  linked entities ("the number of linked entities returned is always limited to 25. If you need
  the remaining results, you will have to perform a browse request",
  [Lookups](https://musicbrainz.org/doc/MusicBrainz_API#Lookups)). Observed: the same recording
  via `recording/<MBID>?inc=releases` lists only 25 of its 47 Releases.
  `metadata_apis/musicbrainz.py::lookup_recording` uses this lookup, so a much-reissued
  recording loses Releases.
- ISRC → recordings: `GET /ws/2/isrc/<isrc>` returns a list of recordings, because one ISRC
  can sit on several recordings
  ([isrc](https://musicbrainz.org/doc/MusicBrainz_API#isrc)). The doc says its `inc=` is
  "identical to a lookup request for a recording", but in practice `inc=releases` came back with
  **no** releases (`GBAYE9701274` → 2 recordings, no release lists). So ISRC → Releases takes
  two or more calls: the ISRC, then a release browse per recording.
- A track MBID (the `MUSICBRAINZ_RELEASETRACKID` tag) also works as `release?track=<MBID>`, a
  browse whose result is the single Release that track is on
  ([Browse](https://musicbrainz.org/doc/MusicBrainz_API#Browse) linked-entity list).

**Name-only search.** `GET /ws/2/release?query=release:"<album>" AND artist:"<artist>"` is a
Lucene search that returns a `score` per hit. `limit` is 1–100, default 25
([Search](https://musicbrainz.org/doc/MusicBrainz_API/Search)). Searchable fields include
`release`, `artist`/`artistname`, `arid`, `rgid`, `barcode`, `catno`, `date`, `country`,
`format`, `status`, `primarytype`, `tracks` (total track count), `tracksmedium`, `mediums`
([Release search fields](https://wiki.musicbrainz.org/MusicBrainz_API/Search/ReleaseSearch)).
Observed: "OK Computer" + Radiohead gave 39 hits, the top 5 all scoring 100 (1997 CD, 2009
2-CD editions, 2016 vinyl). Finding the album is reliable; picking the **edition** is not. To
narrow it, add `tracks:<n>` with the library album's track count, `status:official`,
`primarytype:album`, and a date/year, then take the top hit. Because every hit carries its
`rgid`, falling back to the release *group* is always possible.

**Limits & auth.** Reads need no auth; auth is only for submissions and user data
([Authentication](https://musicbrainz.org/doc/MusicBrainz_API#Authentication)). The rate limit
is 1 req/s average per IP; over it, **all** requests get 503 until the rate drops. A meaningful
User-Agent is required, and "anonymous" agents share a 50 req/s pool
([Rate Limiting](https://musicbrainz.org/doc/MusicBrainz_API/Rate_Limiting)). Observed: the
server answered 503 "currently busy" several times even at under 1 req/s; Bears' one retry
(`core/http.py`) may not be enough for a background Library scan.

## Deezer

**Tracklist.** `GET /album/<id>/tracks` returns `disk_number`, `track_position`, `title`,
`duration` (seconds), `isrc`, and the track `id` (observed). It is paged: 25 by default, with a
`next` URL; `limit=200` returned all 100 tracks of a 100-track album in one call (observed).
`GET /album/<id>` has `upc`, `nb_tracks`, `release_date`, `record_type`, and an embedded
`tracks.data`, but that embedded list stops at 25 and has no `isrc`, `disk_number` or
`track_position` (observed). So use the `/tracks` connection.

**Other ids.** `GET /album/upc:<upc>` returns the album (observed: `upc:634904078164` →
14879699). Deezer's album UPC is the digital product's barcode and does not have to equal the
CD barcode MusicBrainz holds. Here MB's 1997 CD has `724385522925` and Deezer has
`634904078164`.

**Track → album.** `GET /track/<id>` and `GET /track/isrc:<isrc>` each return one track with
**one** `album` (observed: `isrc:GBAYE9701274` → track 138539971 on album 14879699). An unknown
ISRC returns `{"error":{"type":"DataException","message":"no data","code":800}}` with HTTP 200.
There is no "all albums containing this recording" call. `search/track?q=isrc:…` returned 0
(observed). Reissues often get new ISRCs anyway: OKNOTOK's "Airbag" is `GBBKS1700107`, not
`GBAYE9701274`.

**Name-only search.** `GET /search/album?q=artist:"<artist>" album:"<album>"` (advanced
search syntax) gave exactly the original and the OKNOTOK reissue (observed). A free-text
`q=Radiohead OK Computer`, which is what Bears sends today, also returned three tribute albums
by other artists. Each hit has `nb_tracks` and `record_type`, which helps filtering. Deezer
usually has one or two editions per album, so the edition choice is easier than on MusicBrainz,
but those editions are Deezer's, not the user's physical one.

**Limits & auth.** No token is needed for public catalog reads (all calls above were
anonymous). The limit Bears paces to, 50 requests per 5 seconds, is cited in `core/http.py`
without a link; the reference that documented it is now behind login, so it could not be
re-checked against a primary source. Error responses come back as HTTP 200 with an `error`
object, so check the body, not the status.

## iTunes (Apple Search API)

**Tracklist.** `GET https://itunes.apple.com/lookup?id=<collectionId>&entity=song` returns a
`collection` row and then `track` rows with `discNumber`, `discCount`, `trackNumber`,
`trackCount`, `trackName`, `trackTimeMillis`, `trackId`
([Search API](https://performance-partners.apple.com/search-api), lookup examples and sample
result). **Pass `limit=200`**: without it, a 103-track album returned 51 rows (1 collection +
50 tracks); with it, 104 (observed). Results carry no ISRC and no UPC field (observed;
Apple's sample result lists none either).

**Other ids.** Apple documents `lookup?upc=<upc>&entity=song` ("Look up an album by its UPC,
including the tracks on that album"), plus AMG ids and ISBN. There is **no ISRC lookup**:
`lookup?isrc=GBAYE9701274` returned 0 results (observed).

**Track → album.** `lookup?id=<trackId>` returns the track with its single `collectionId`
(observed: 1097861769 → 1097861387). There is no way to list other albums with the same
recording.

**Name-only search.** `GET /search?term=<artist album>&entity=album&media=music`. Use
`attribute=albumTerm` (or `artistTerm`) to say which field the term matches; `limit` is 1–200,
default 50; `country` defaults to US
([Search API](https://performance-partners.apple.com/search-api)). Observed: free text
"Radiohead OK Computer" ranked the real album first but mixed in tributes and *In Rainbows*.
Results must be filtered on `artistName`/`collectionName`; `trackCount` helps. The catalog is
per-country, so an album missing from the US store is missing from results unless `country=`
is set.

**Limits & auth.** No key. "The Search API is limited to approximately 20 calls per minute
(subject to change)"; Apple gives no separate figure for lookups
([Search API](https://performance-partners.apple.com/search-api)). Bears applies the same
3-second pacing to both.

## What Bears already calls vs what would be new

| Source | Already called (`backend/bears/core/metadata_apis/`) | New for Library / Missing tracks |
|---|---|---|
| MusicBrainz | `recording/<MBID>?inc=releases+artist-credits+media+release-groups` (`lookup_recording`, capped at 25 Releases, see above); `release?query=` (`search_releases`, cover search); `recording?query=` (`search_recordings`) | `release/<MBID>?inc=recordings+isrcs+artist-credits` (the tracklist); `release?recording=<MBID>` browse (all Releases of a track); `isrc/<isrc>` |
| Deezer | `search/track`, `search/album` (free text), `playlist/<id>` | `album/<id>/tracks?limit=…`; `album/<id>`; `track/<id>` or `track/isrc:<isrc>`; `album/upc:<upc>` |
| iTunes | `search?term=&entity=song\|album` | `lookup?id=<collectionId>&entity=song&limit=200`; `lookup?id=<trackId>`; `lookup?upc=` |
| AcoustID | `v2/lookup` with `meta=recordings releasegroups` | — (gives recording MBIDs, which then go through MusicBrainz) |

## Takeaways for "where an album's Release link is stored"

- Only **MusicBrainz** identifies the user's actual edition and can list every Release a
  recording is on. Its Release MBID (the `MUSICBRAINZ_ALBUMID` tag Picard and the importer
  write) is enough to get the full tracklist in one call, with recording ids and ISRCs to match
  library tracks.
- **Deezer** gives a complete tracklist with ISRCs from an album id, but it is Deezer's edition
  and track → album gives only one album. Fine as a fallback link; it would need its own
  stored id (there is no Deezer album-id tag convention).
- **iTunes** gives a complete tracklist from a collection id (with `limit=200`) but no ISRC,
  so matching library tracks to it relies on disc/track number + title. It is the weakest of
  the three for Missing tracks.
- Matching a library track to a Release's track works best by recording MBID, then ISRC, then
  disc/track number + normalized title + duration. ISRCs change across reissues (OK Computer
  1997 vs OKNOTOK), so an ISRC match confirms one edition and does not identify the album.
- Name-only albums: MusicBrainz finds the release group reliably and the edition only with
  `tracks:` and date filters. Deezer's fielded search is precise but limited to its own
  editions. iTunes needs client-side filtering.
