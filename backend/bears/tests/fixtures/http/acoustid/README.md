# AcoustID API, recorded 2026-12-18

| File | What |
|---|---|
| `lookup_request.json` | The fingerprint and duration `fpcalc` (chromaprint 1.6.1) gives for Nine Inch Nails, "999,999" (The Slip, CC BY-NC-SA 3.0 US; manual-env recording A, `bears.tests.manual_env.recordings`). The live test looks it up again. |
| `lookup.json` | `lookup_fingerprint(<that fingerprint>, <that duration>)`: `GET https://api.acoustid.org/v2/lookup?client=…&fingerprint=…&duration=…&meta=recordings+releasegroups&format=json`, whole. |

Its recording id is what `../musicbrainz/lookup_recording.json` looks up.
