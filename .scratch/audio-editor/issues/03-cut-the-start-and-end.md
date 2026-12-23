# 03: Cut the start and end, heard live

**What to build:** The user sets where the track starts and ends, roughly by dragging the Start
and End boxes on the whole-track waveform, precisely in the Start and End panels' close-ups and
fields, and hears the result live. Nothing is saved yet. Spec: `.scratch/audio-editor/spec.md`
(stories 10, 13–21, 23–29, 31–36, 40, 57–58; "The cut rules"; "The page"). Look and feel:
variant B on `prototype/audio-editor-layout` (commit `87ee468`), run with `pnpm dev`, open
`/audio-editor?track=<id>`.

**Blocked by:** 02

**Status:** resolved (implemented 2026-12-23; manual check pending)

- [x] Whole-track waveform: cut points as thin yellow markers, cut-away parts faded; two boxes
      ("Start close-up", "End close-up") with dark grips on both edges. A box drags from anywhere
      inside it once the pointer travels 4 px; a press that doesn't travel seeks. The cut has no
      handles here.
- [x] Dragging a box moves its cut point by exactly the same amount; the box stops where its cut
      must (track ends, 1 s minimum) and the Start box can't pass the End box. From the
      prototype (`view` holds each box's left edge, `place` keeps a box inside the track):

      ```ts
      let delta = place(f) - view[edge]
      if (edge === 'start') {
        delta = Math.min(delta, c.end - MIN_LENGTH - c.start, view.end - view.start)
        delta = Math.max(delta, -c.start)
      } else {
        delta = Math.max(delta, c.start + MIN_LENGTH - c.end, view.start - view.end)
        delta = Math.min(delta, duration - c.end)
      }
      ```
- [x] Start and End panels, side by side from `md` (768px: the side rail appears), stacked below.
      Each has its title, "▶ Play the start" / "▶ Play the end" (about 5 s from the new start /
      up to the new end), a 150 px close-up of a 10 s window (or the whole track if shorter), and
      the cut field (m:ss.cc) with −/+ 0.1 s nudges.
- [x] In a close-up, the cut is a thick yellow line with a grip tab on the kept side, grabbable
      anywhere along the line; it grows and shows "Start 0:02.45" on hover/drag; dragging clamps
      to what the close-up shows. A click away from handles seeks.
- [x] A close-up's window starts centred on its cut point and moves only when its box is dragged
      (Reset re-centres both; Trim silence and Save will too).
- [x] The 1 s minimum holds for every drag, typed value and nudge, without an error message.
- [x] Playback follows the cut live: starts at the new start (or the playhead, if inside the
      cut), stops at the new end, and picks up changes while playing.
- [x] Reset (shown when changed) puts the cut back to the whole track. The footer bar, sticky in
      the content column (never over the side rail's theme switcher; above the phone nav bar),
      shows "<length now> → <length after>".
- [x] Leaving with unsaved changes asks "Discard your changes?" (router blocker for in-app
      navigation, `beforeunload` for the tab); "Back to the Library" reads "Back (discard
      changes)" then.
- [x] Vitest: each cut handle's and field's limits; the box move (cut rides along, boxes never
      cross, stop at the cut's limits); time parsing and formatting.
