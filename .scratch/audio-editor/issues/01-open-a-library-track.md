# 01: Open a Library track in the Audio editor

**What to build:** From a Library track's modal, "Send to audio editor" opens the Audio editor on
that track: its title, artist, format and bitrate, and the whole-track waveform drawn from
server-side peaks. Nothing plays or edits yet. Spec: `.scratch/audio-editor/spec.md` (stories
1–9, 12; "API": `GET /tracks/{id}` and `/peaks`; "The page" header and whole-track waveform;
"Library side").

**Blocked by:** None (can start immediately)

**Status:** resolved (implemented 2026-12-23; manual check pending)

- [x] `GET /api/audio-editor/tracks/{id}` returns title, artist, format, bitrate, sample rate,
      channels, length (read from the file) and `editable` / `reason` from
      `bears.core.library_edits.track_for_editing`; 404 for a track not in the Library.
- [x] `GET /api/audio-editor/tracks/{id}/peaks`: min/max pairs at 100 per second of audio,
      channels folded into one, decoded with ffmpeg, sent compactly (signed bytes or
      equivalent). An hour-long track stays under ~1 MB.
- [x] The page at `/audio-editor?track=<id>` shows the header (title, artist, format · bitrate,
      "Back to the Library") and the full-width whole-track waveform (about 96 px), drawn on a
      canvas in colour tokens only, redrawn when the theme changes.
- [x] `/audio-editor` with no track: a short pointer to open a track from the Library (link).
      Unknown track: a clear message and the link. A track that isn't editable: the reason
      ("Waiting for Navidrome to rescan") and the link, no editor.
- [x] The Library track modal's "Send to audio editor" link is disabled while the track has a
      Pending move, with the reason as its title. Its code comment, which today reads "The audio
      editor opens the track read-only while it has a Pending move.", is corrected.
- [x] Opening the editor closes the Library's floating preview player.
- [x] The module's backend imports only `bears.core` and itself (`test_module_boundaries.py`).
- [x] Backend HTTP tests (prior art: `tests/modules/library/test_track_audio_http.py`, the
      `tone_file` fixture): opening an editable track, an unknown one (404), one with a Pending
      move (not editable, with the reason); peaks count ≈ 100 × seconds, and a louder tone gives
      larger peaks.
- [x] Vitest: down-sampling peaks for a given width.
- [x] Smoke scenario: open the editor on a seeded track; no console errors, no second audio
      player.
