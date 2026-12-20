# Discogs API, recorded 2026-12-20

| File | Request (`bears.core.metadata_apis.discogs`) |
|---|---|
| `search_releases.json` | `search_releases("Defiance Demo 1987", 16)`: `GET https://api.discogs.com/database/search?q=Defiance+Demo+1987&type=release&per_page=16` |

Sent with a personal access token in the `Authorization` header (`Discogs token=...`); the token
is not in the file. `results` trimmed to 3 (`pagination` is untrimmed). The query was picked for
an obscure release: the second result has no image, so its `cover_image` is Discogs' placeholder
(`.../images/spacer.gif`) and its `thumb` is empty. Artist names carry Discogs' disambiguation
number (`Defiance (10)`).
