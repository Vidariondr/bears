# MusicBrainz API, recorded 2026-12-18

| File | Request (`bears.core.metadata_apis.musicbrainz`) |
|---|---|
| `search_recordings.json` | `search_recordings("Pixies Wave of Mutilation", 10)`: `GET https://musicbrainz.org/ws/2/recording?query=Pixies+Wave+of+Mutilation&limit=10&fmt=json` |
| `search_recordings_nin.json` | `search_recordings("Nine Inch Nails 999,999", 10)`: `GET https://musicbrainz.org/ws/2/recording?query=Nine+Inch+Nails+999%2C999&limit=10&fmt=json`. Kept for its recordings with several Releases ("Hypercloser": 3, one a Compilation) and one on disc 2 ("Paper Nickels") |
| `search_releases.json` | `search_releases("Pixies Doolittle", 24)` (what the Cover Art Archive cover search asks): `GET https://musicbrainz.org/ws/2/release?query=Pixies+Doolittle&limit=24&fmt=json` |
| `lookup_recording.json` | `lookup_recording("30f3f33e-8d0c-4e69-8539-cbd701d18f28")`, the recording `../acoustid/lookup.json` names (Nine Inch Nails, 999,999; 8 Releases of The Slip): `GET https://musicbrainz.org/ws/2/recording/30f3f33e-8d0c-4e69-8539-cbd701d18f28?fmt=json&inc=releases%2Bartist-credits%2Bmedia%2Brelease-groups` |
| `search_recordings_feat.json` | `search_recordings("Rihanna We Found Love Calvin Harris", 10)`: `GET https://musicbrainz.org/ws/2/recording?query=Rihanna+We+Found+Love+Calvin+Harris&limit=10&fmt=json`. Its 4th recording is `lookup_recording_feat.json`'s |
| `lookup_recording_feat.json` | `lookup_recording("80c7772f-0a28-4d1a-80c2-983c245730ce")`: "We Found Love (Calvin Harris extended mix)", credited "Rihanna feat. Calvin Harris", on Rihanna's album Talk That Talk (issue 20: Separate artists, album artist from the Release): the same request |
| `lookup_recording_e.json` | `lookup_recording("5b9b9d94-82df-44c7-bfa9-9e02ee0905ca")`, manual-env recording E (Gymnopedie No 1, on Pretentious Game OST, 2011): the same request for that recording |

`search_recordings.json`: `recordings` and `releases` trimmed to 3 (`count` is untrimmed).
`search_recordings_nin.json`: `recordings` trimmed to the first 6, every Release kept.
`search_recordings_feat.json`: `recordings` trimmed to the first 4, every Release kept. The
lookups are whole.
