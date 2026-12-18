Type: prototype
Status: resolved

# Library screens

## Question

What do the artist, album and track views look like, with Missing tracks on the album view, the scattered-album flag, and preview playback sharing the one audio player?

## Answer

Resolved 2026-12-18 (prototype with the user). Prototype: branch `prototype/library-screens`
(never merged), `/tag-editor?variant=D` in `pnpm dev`; variants A–C there are the ones not chosen.

**Variant D, "Table + modal"**, chosen over columns (A), drill-down pages (B) and the table
with a side sheet (C).

1. **One album table is the Library screen.** Columns: cover, album, album artist, year,
   tracks (`12/14` against the linked Release, shown in the warning color when tracks are
   missing; a plain count when unlinked), Release source, flags (scattered, pending move).
   Search covers album, artist and track titles. Filter chips with counts: Has Missing tracks,
   Scattered, No Release linked, Pending moves.
2. **No separate artist page.** Clicking an album artist filters the table and shows a strip
   with the artist's name, album and track counts, and a clear button (where artist-wide
   actions would go).
3. **Album view = the row expanded in place**: Release line (source, Find / Refresh Release,
   Write Release to files), a scattered note listing the folders, album actions (Edit album,
   Change cover), then the tracklist with **Missing tracks as greyed, dashed rows in their
   track-number place**. On a scattered album each track row shows its folder.
4. **Track view = a modal with editable tags**, opened by clicking a track row: every tag is an
   input straight away (changed fields marked, Save counts them and is disabled until
   something changes; Cancel, Esc and clicking outside close it). Separate artists are typed
   with `; `. File path and format below the fields; Move to album, Send to audio editor and
   Redownload in its footer. Changing album, album artist or year shows "this track leaves
   *<album>* and becomes its own album" inline; Save still goes through the PID prompt from
   **Edit safety in the Library**.
5. **The preview player is its own small floating window** (bottom right), separate from the
   modal: it appears when any play button is pressed (table row or modal), survives closing the
   modal, and closes with ✕. Still the one app player. It needs a **volume slider** (the
   prototype lacks one; remembered like the importer's).
6. Pending move and Redownload requested show as small badges on the track row.

New tickets for the three placeholder actions the prototype showed: **Find download for a
Missing track**, **Gather a scattered album into one folder**, **Rename an artist across the
Library**.
