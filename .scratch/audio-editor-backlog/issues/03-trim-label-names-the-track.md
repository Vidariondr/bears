# 03: A Trim in Recent edits doesn't say which track it trimmed

**What's wrong:** a Trim's Recent edits label is only what was cut, e.g. "Trim: 0:05.0 off the
start, 0:05.4 off the end, 3 s fade out" (`label` in
`backend/bears/modules/audio_editor/trim.py:80`). The Library's own edits name what they changed
("Edit album “…”", "Rename artist “…” to “…”"), so after a few Trims the list can't be told
apart. The label should name the track, e.g. "Trim “Bad Reputation”: 0:05.0 off the start, …".
Recent edits shows the label word for word (`frontend/src/modules/library/RecentEdits.tsx:96`).

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Found at `/manual-test` of `.scratch/audio-editor/` on 2026-12-24, commit `0ca5832`, case
"Audio editor: Trim a FLAC track, then Undo" (Bad Reputation, Avicii). Expected per the case:
Recent edits lists "Trim: 0:05.0 off the start, 0:05.4 off the end, 3 s fade out". User's note,
verbatim (its second half is issue library-backlog 06):

> while everything works, the undo in the library view doesn't say what track the trim was done
> to. Also, when I undo things, there is no need to have both the cut and the undo of it in the
> recent edits list, since the track is the same as it was before both of them.

Evidence, after the run:

```
$ scripts/manual-env edits
Edits (8), newest first:
  id  undone  undo of  label
  8   -       7        Undo: Trim: 0:05.0 off the start, 1:32.6 off the end, 3 s fade out
  7   yes     -        Trim: 0:05.0 off the start, 1:32.6 off the end, 3 s fade out
  6   -       5        Undo: Trim: 0:05.0 off the start, 0:11.2 off the end, 2 s fade in
  5   yes     -        Trim: 0:05.0 off the start, 0:11.2 off the end, 2 s fade in
  4   -       3        Undo: Trim: 0:05.0 off the start, 0:05.4 off the end, 3 s fade out
  3   yes     -        Trim: 0:05.0 off the start, 0:05.4 off the end, 3 s fade out
  2   -       1        Undo: Trim: 0:05.0 off the start, 0:05.4 off the end, 3 s fade out
  1   yes     -        Trim: 0:05.0 off the start, 0:05.4 off the end, 3 s fade out
```

Regression case: "Recent edits: a Trim names its track, and an undone edit shows once" in
`docs/manual-test-cases.md`.
