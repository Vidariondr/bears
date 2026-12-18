# iTunes Search API, recorded 2026-12-18

| File | Request (`bears.core.metadata_apis.itunes`) |
|---|---|
| `search_song.json` | `search("Pixies Wave of Mutilation")`: `GET https://itunes.apple.com/search?term=Pixies+Wave+of+Mutilation&entity=song` |
| `search_album.json` | `search("Pixies Doolittle", "album")`: `GET https://itunes.apple.com/search?term=Pixies+Doolittle&entity=album` |

`results` trimmed to 3 (`resultCount` is the untrimmed count).
