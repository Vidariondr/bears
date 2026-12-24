# Deezer API, recorded 2026-12-18

| File | Request (`bears.core.metadata_apis.deezer`) |
|---|---|
| `search_track.json` | `search_track("Pixies Wave of Mutilation")`: `GET https://api.deezer.com/search/track?q=Pixies+Wave+of+Mutilation` |
| `search_album.json` | `search_album("Pixies Doolittle")`: `GET https://api.deezer.com/search/album?q=Pixies+Doolittle` |
| `track.json` | `get_track(945382)` ("Wave of Mutilation"): `GET https://api.deezer.com/track/945382` (recorded 2026-12-24; `available_countries` trimmed to 3) |

`data` trimmed to 3 (`total` and `next` are untrimmed). No recording for `get_playlist`: nothing
in Bears reads a playlist yet.
