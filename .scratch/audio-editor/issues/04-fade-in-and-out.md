# 04: Fade in and out, heard live

**What to build:** The user adds a fade in from the new start and a fade out to the new end,
sees them on the waveforms and hears them live. Spec: `.scratch/audio-editor/spec.md` (stories
11, 22–23, 26–27, 30–31; "The cut rules"). Look and feel: variant B on
`prototype/audio-editor-layout` (commit `87ee468`).

**Blocked by:** 03

**Status:** resolved (implemented 2026-12-23; manual check pending)

- [x] In each close-up, a round yellow knob on the fade curve (arrow pointing the way that
      lengthens the fade) drags the fade length; the faded stretch is tinted; the knob grows and
      shows "Fade in 3.0 s" on hover/drag; dragging clamps to the close-up.
- [x] Each panel has a fade-length field (seconds) with −/+ 0.1 s nudges.
- [x] `fadeIn + fadeOut ≤ end − start` holds for every drag, typed value and nudge, without an
      error message.
- [x] Every waveform draws the kept audio as it will sound (fades shrink it).
- [x] Playback applies the fades through the gain node with one quarter-sine curve, the same as
      ffmpeg's `afade curve=qsin`. From the prototype:

      ```ts
      function gainAt(cut: Cut, t: number): number {
        if (t < cut.start || t > cut.end) return 0
        let g = 1
        if (cut.fadeIn > 0 && t < cut.start + cut.fadeIn) g *= Math.sin(((t - cut.start) / cut.fadeIn) * (Math.PI / 2))
        if (cut.fadeOut > 0 && t > cut.end - cut.fadeOut) g *= Math.sin(((cut.end - t) / cut.fadeOut) * (Math.PI / 2))
        return g
      }
      ```
- [x] "Play the start" / "Play the end" include the fades.
- [x] If 05 has landed: saving a Trim with fades works end to end (the backend already renders
      them). (Checked at the merge: `test_save_trim_http.py` saves fades over `/trim` on every lossless format.)
- [x] Vitest: the fade limits; `gainAt`.
