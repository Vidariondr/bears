# ListenBrainz API, recorded 2026-12-22 (user `rob`, no token)

| File | Request (`bears.core.metadata_apis.listenbrainz`) |
|---|---|
| `createdfor.json` | `created_for("rob")`: `GET https://api.listenbrainz.org/1/user/rob/playlists/createdfor?count=100` |
| `playlist.json` | `get_playlist("ff1a1044-f7ba-473d-ada2-e4dff230ca66")`: `GET https://api.listenbrainz.org/1/playlist/ff1a1044-f7ba-473d-ada2-e4dff230ca66` |

`createdfor.json` keeps 6 of its 46 `playlists` (`count`, `playlist_count` untrimmed), the ones
the classification tests need: one each of Daily Jams, Weekly Exploration and Weekly Jams, then
Top Discoveries of 2025, an LB Radio playlist and an old one with no `source_patch`.
`playlist.json` keeps its first 5 of 50 tracks (4 distinct covers and one more).
