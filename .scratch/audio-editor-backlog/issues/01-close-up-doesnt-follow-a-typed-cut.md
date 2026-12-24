# 01: A typed cut point leaves its close-up, and dragging the box can't bring it back

**What's wrong:** typing a value in **Start** or **End** (or nudging it) changes the cut but not
the close-up's window. When the new cut point lies outside the window, the close-up shows
neither the cut line nor the fade knob. Dragging the box to bring it into view doesn't work:
`moveBox` (`frontend/src/modules/audio-editor/cut.ts:119`) moves the cut point by the same amount
as the box, so the cut stays outside the window. The fade knob sits on the cut, so after typing a
cut the fade can only be typed too, never dragged.

This follows the spec as written: "A window moves only when its box is dragged, or when Trim
silence, Reset or Save sets a new cut (they re-centre both)" (`.scratch/audio-editor/spec.md`,
"The cut rules"). `index.tsx:284-285`: "The boxes move only when dragged, or when `recentre`
sets a new cut." `setField` (`cut.ts:49`) touches only the cut. The rule needs changing, for
example: a typed or nudged value outside its close-up re-centres that close-up on it, or a box
drag carries the cut only while the cut is inside the box.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Found at `/manual-test` of `.scratch/audio-editor/` on 2026-12-24, commit `0ca5832`, case
"Fade in and out" on Friend of Mine (Avicii): set **Start** to `0:10.00` and **End** to
`0:30.00` by typing, then drag each close-up's fade knob. Expected: the close-ups show the cut,
and the knobs can be dragged. User's note, verbatim:

> when typing in values, the windows don't move. When I try to move them to the cut, the cut
> moves with them, even though they're outside the cut. So when you type the value in, you can
> never move the window to see the cut after that. Which also means you can't use the fade
> feature, unless you also type it in.

Regression case: "Audio editor: a typed cut point brings its close-up along" in
`docs/manual-test-cases.md`.
