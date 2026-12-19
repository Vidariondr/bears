# 34: Undo can be undone, again and again, with a growing "Undo: Undo: …" label

**What's wrong:** In the Library's **Recent edits**, an Undo is recorded as a new edit labelled
"Undo: <label>", and every edit not yet undone gets an **Undo** button, including those. So an
Undo can be undone (in effect a Redo), and that one again, forever, each adding another "Undo: "
to the label. The spec only asks for "Undo on recent edits, refused when the file changed outside
Bears" (`.scratch/library/spec.md`, user story 27); it says nothing about undoing an Undo, so
whether this should be a proper Redo, or no button at all on an Undo entry, is open.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

## Found by hand

`/manual-test` of the Library, commit `8d6d3ab` (branch `library`), case "Edit a track's genre,
then Undo": open Pure Tone's track modal, type `Ambient` in **Genre**, **Save**, then **Undo** in
Recent edits.

Expected: the genre is gone again (it was: the case passed).

User's note, verbatim: "I clicked undo, but then undo undo appeared and I can just keep doing it
forever."

## Evidence

`curl -s "localhost:8100/api/library/edits?limit=30"` after the run (id | label | undone, undo_of):

```
3 | Undo: Undo: Edit “Pure Tone” | undone False, undo_of 2
2 | Undo: Edit “Pure Tone”       | undone True,  undo_of 1
1 | Edit “Pure Tone”             | undone True,  undo_of None
```

The label comes from `backend/bears/core/library_edits/engine.py` (`f"Undo: {entry.label}"`,
`undo_of=entry.id`, around line 859); the button from
`frontend/src/modules/library/RecentEdits.tsx` (around line 103), shown for any entry that isn't
`undone`.
