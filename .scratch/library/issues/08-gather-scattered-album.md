Type: grilling
Status: resolved

# Gather a scattered album into one folder

## Question

What does "Gather into one folder" on a scattered album do? Which folder wins (the layout
template's path for the album, or the folder holding most tracks)? It's a move without a
retag, so the PID is unaffected (`docs/navidrome-pid.md`), but what about clashing file names,
other files left in the old folders (cover images, empty folders), and Undo? Is it
all-or-nothing like other album-wide edits (**Edit safety in the Library**,
`04-edit-safety.md`)?

## Answer

Resolved 2026-12-18 (grilling with the user). Terms: **Scattered album**, **Gather** (`GLOSSARY.md`).

1. **Scattered doesn't depend on the template.** An album is scattered when its tracks don't
   share one album folder. Sibling folders under one parent, each holding the tracks of a
   single disc number (by disc tag, not folder name), count as one album folder: `Album/CD1` +
   `Album/CD2` isn't scattered. Changing the layout template never changes which albums are
   flagged and never moves files by itself.
2. **Target = the layout template's full path** for each track (folder and file name), as the
   importer's Accept does. With a disc folder in the template, Gather produces `Album/CD1`,
   `Album/CD2`; with a flat template, one folder (an old `CD1/`+`CD2/` album gets flattened).
   Gather isn't offered when the tracks' album-level tags (album, album artist) differ; it
   says to edit the album first.
3. **A move only, no retag**, so no PID prompt (`docs/navidrome-pid.md`: a move with an
   unchanged PID keeps ids).
4. **Clashes block.** If a target path already holds a file (a duplicate or an unrelated file),
   Gather is disabled and lists the clashes; never overwrite, never add a suffix.
5. **What's left behind**: a sidecar with a track's file name (`Title.lrc`) moves with it; a
   Folder cover moves in only if the target has none; folders left completely empty are
   deleted; anything else stays, and the result lists the folders left behind with their
   contents. Bears never deletes non-audio files.
6. **Safety**: all-or-nothing like other album-wide edits (`04-edit-safety.md`): a failed move
   puts back the files already moved. One Undo entry for the whole Gather (moves everything
   back, recreates removed folders). One Navidrome scan after.
7. **Preview first**: "Move N tracks from M folders into `…`", each track's from → to, clashes,
   files that will stay behind; the Gather button is disabled while there are clashes.
8. **Disabled while the album has a Pending move** ("waiting for the Navidrome scan"), to stay
   clear of the retag + move landmine.
9. **Out of scope**: moving an album that sits whole in one folder but not at its layout path
   (including bringing the library in line after a template change). Same mechanism; a
   possible later effort.
