# MusicBrainz API, recorded 2026-12-18

| File | Request (`bears.core.metadata_apis.musicbrainz`) |
|---|---|
| `search_recordings.json` | `search_recordings("Pixies Wave of Mutilation", 10)`: `GET https://musicbrainz.org/ws/2/recording?query=Pixies+Wave+of+Mutilation&limit=10&fmt=json` |
| `search_releases.json` | `search_releases("Pixies Doolittle", 24)` (what the Cover Art Archive cover search asks): `GET https://musicbrainz.org/ws/2/release?query=Pixies+Doolittle&limit=24&fmt=json` |
| `lookup_recording.json` | `lookup_recording("30f3f33e-8d0c-4e69-8539-cbd701d18f28")`, the recording `../acoustid/lookup.json` names (Nine Inch Nails, 999,999): `GET https://musicbrainz.org/ws/2/recording/30f3f33e-8d0c-4e69-8539-cbd701d18f28?fmt=json&inc=releases%2Bartist-credits` |

`recordings` and `releases` in the searches trimmed to 3 (`count` is untrimmed); the lookup is
whole.
