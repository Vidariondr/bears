# 07: Trim silence

**What to build:** A Trim silence button sets Start and End to where the audio actually begins
and ends, as a suggestion the user can adjust before saving. Spec:
`.scratch/audio-editor/spec.md` (stories 38–39; "API": `/silence`).

**Blocked by:** 03

**Status:** resolved (implemented 2026-12-23; manual check pending)

- [x] `GET /api/audio-editor/tracks/{id}/silence` returns `{start, end}`: where the audio first
      and last rises above −50 dBFS (ffmpeg `silencedetect`), padded by 0.05 s and kept within
      the track; the whole track when there's nothing to cut.
- [x] Trim silence in the footer bar sets the cut from it (fades kept, within the cut rules),
      re-centres both close-ups, and saves nothing.
- [x] Backend HTTP tests: a tone with silence at both ends gives cut points just outside the
      tone; a tone without silence gives the whole track.
