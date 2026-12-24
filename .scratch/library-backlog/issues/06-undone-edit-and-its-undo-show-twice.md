# 06: An undone edit and its Undo show as two Recent edits entries

**What's wrong:** undoing a Library edit adds a second entry to Recent edits ("Undo: <label>")
next to the original, which then reads "Undone". The pair says one thing twice: the files are as
they were before both. The Undo entry has no button of its own (`canUndo` is false for an entry
with `undo_of`, `frontend/src/modules/library/editOutcome.ts:21`), so it only adds a line. Recent
edits could show the undone edit once, as "Undone" with when, and leave the Undo entry out of
the list (the history keeps it: `undo_of` in `backend/bears/core/library_edits/engine.py`). This
applies to every Library edit, not only a Trim.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

Found at `/manual-test` of `.scratch/audio-editor/` on 2026-12-24, commit `0ca5832`, case
"Audio editor: Trim a FLAC track, then Undo" (Bad Reputation, Avicii): save a Trim, then Undo it
from the "Trimmed" notice. User's note, verbatim (its first half is issue audio-editor-backlog
03):

> while everything works, the undo in the library view doesn't say what track the trim was done
> to. Also, when I undo things, there is no need to have both the cut and the undo of it in the
> recent edits list, since the track is the same as it was before both of them.

Evidence: 4 Trims, each undone, make 8 entries (`scripts/manual-env edits` after the run):

```
  id  undone  undo of  label
  8   -       7        Undo: Trim: 0:05.0 off the start, 1:32.6 off the end, 3 s fade out
  7   yes     -        Trim: 0:05.0 off the start, 1:32.6 off the end, 3 s fade out
  ...
  2   -       1        Undo: Trim: 0:05.0 off the start, 0:05.4 off the end, 3 s fade out
  1   yes     -        Trim: 0:05.0 off the start, 0:05.4 off the end, 3 s fade out
```

Regression case: "Recent edits: a Trim names its track, and an undone edit shows once" in
`docs/manual-test-cases.md`.
