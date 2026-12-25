# Deezer API, recorded 2026-12-18

| File | Request (`bears.core.metadata_apis.deezer`) |
|---|---|
| `search_track.json` | `search_track("Pixies Wave of Mutilation")`: `GET https://api.deezer.com/search/track?q=Pixies+Wave+of+Mutilation` |
| `search_album.json` | `search_album("Pixies Doolittle")`: `GET https://api.deezer.com/search/album?q=Pixies+Doolittle` |
| `track.json` | `get_track(945382)` ("Wave of Mutilation"): `GET https://api.deezer.com/track/945382` (recorded 2026-12-24; `available_countries` trimmed to 3) |
| `album.json` | `get_album("106387")` (Doolittle): `GET https://api.deezer.com/album/106387` (recorded 2026-12-24; all 15 embedded `tracks.data` kept, untrimmed: the album page lists them) |
| `search_album_fielded.json` | `search_album(deezer_query("Imagine Dragons", "Smoke + Mirrors"))` (Find Release, an Incoming album's Release search): `GET https://api.deezer.com/search/album?q=artist%3A%22Imagine+Dragons%22+album%3A%22Smoke+%2B+Mirrors%22` (recorded 2026-12-25). The same fielded search for `"Pixies"` / `"Doolittle"` answered `{"data": [], "total": 0}` that day while the plain `Pixies Doolittle` found it: Deezer's advanced search misses some albums |
| `album_tracks.json` | `get_album_tracks("11428620")` (Smoke + Mirrors (Deluxe), 21 tracks): `GET https://api.deezer.com/album/11428620/tracks?limit=…` and its `next` pages, saved as one `{"data": [...], "total": 21}` (recorded 2026-12-25; untrimmed) |
| `search_artist.json` | `search_artist("Pixies")`: `GET https://api.deezer.com/search/artist?q=Pixies` (recorded 2026-12-25) |
| `artist.json` | `get_artist(652)` (Pixies): `GET https://api.deezer.com/artist/652` (recorded 2026-12-25) |
| `artist_top.json` | `get_artist_top(652)`: `GET https://api.deezer.com/artist/652/top?limit=10` (recorded 2026-12-25) |
| `artist_albums.json` | The first page `get_artist_albums(652)` would read, asked with `limit=3` instead of 100 so that it has a `next`: `GET https://api.deezer.com/artist/652/albums?limit=3` (recorded 2026-12-25; untrimmed, `total` 49) |

`data` trimmed to 3 (`total` and `next` are untrimmed). No recording for `get_playlist`: nothing
in Bears reads a playlist yet.
