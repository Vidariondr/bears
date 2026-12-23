# 02: Listen to the track

**What to build:** In the editor, Play/Pause plays the track; the playhead moves across the
waveform and the time shows next to Play; a click on the waveform seeks. AIFF plays too. Spec:
`.scratch/audio-editor/spec.md` (stories 34, 37; "API": `/audio`; "Preview playback").

**Blocked by:** 01

**Status:** resolved (implemented 2026-12-23; manual check pending)

- [x] `GET /api/audio-editor/tracks/{id}/audio` streams the file with Range support (206) so the
      player can seek; AIFF is transcoded to FLAC for the preview, every other format is sent as
      is.
- [x] One `<audio>` element, routed through a Web Audio gain node (unity gain for now: cut and
      fades arrive in 03/04), is the page's only player.
- [x] Play/Pause under the whole-track waveform, "m:ss.cc / m:ss" beside it, the playhead drawn
      on the waveform, click to seek (while playing, playback continues from there).
- [x] Backend HTTP tests: a Range request gets 206 and the right bytes; an AIFF track comes back
      as FLAC (content type and decodable).
- [x] Smoke: the editor scenario still has exactly one audio player and no console errors.
