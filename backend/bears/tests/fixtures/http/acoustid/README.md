# AcoustID API, recorded 2026-12-18

| File | What |
|---|---|
| `lookup_request.json` | The fingerprint and duration `fpcalc` (chromaprint 1.6.1) gives for Nine Inch Nails, "999,999" (The Slip, CC BY-NC-SA 3.0 US; manual-env recording A, `bears.tests.manual_env.recordings`). The live test looks it up again. |
| `lookup.json` | `lookup_fingerprint(<that fingerprint>, <that duration>)`: `GET https://api.acoustid.org/v2/lookup?client=…&fingerprint=…&duration=…&meta=recordings+releasegroups&format=json`, whole. |

Its recording id is what `../musicbrainz/lookup_recording.json` looks up.

## Downloader Verification, recorded 2026-12-22

The same `lookup_fingerprint` request, for the `fpcalc` fingerprints of tracks from the user's
`test_music/` (and one made-up sound). Results, their recordings and each recording's release
groups are trimmed to the first 3.

| File | What |
|---|---|
| `lookup_take_on_me.json` | a‐ha, "Take On Me" (Hunting High and Low, FLAC). Its artist is spelled with MusicBrainz's "‐" (U+2010), not "-". |
| `lookup_without_you.json` | Avicii feat. Sandro Cavazza, "Without You" (AVĪCI (01), FLAC): the user's "Without You", whose recording MBID differs from ListenBrainz's. |
| `lookup_unknown.json` | 30 s of a 440 Hz tone mixed with noise (ffmpeg `sine` + `anoisesrc`): AcoustID knows nothing (`results: []`). |
