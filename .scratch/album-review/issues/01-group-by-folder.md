# 01: Tracer bullet: files in one folder become an Incoming album in the list

**What to build:** the importer notices that Incoming tracks arrived in the same folder of the
import folder and keeps them together as an **Incoming album**. The Importer list is split by
folder: one box per Incoming album (heading row: the folder name until 02 gives it an album
name, "N files"; its members listed under it), then a **Single tracks** box with everything
else. Clicking a member opens today's single-track review for it, so each member is still
reviewed and Accepted on its own in this ticket. Spec: `.scratch/album-review/spec.md`
(Decisions "Where an Incoming album comes from", Layout "The list is split by folder").
Layout: the prototype's list (branch `prototype/incoming-album`, commit `6b9273b`, `VariantC.tsx` `List`,
`/importer?variant=D`); rewrite, don't copy.

**Blocked by:** None

**Status:** resolved (implemented 2026-12-25; manual check pending)

- [x] Grouping rule as a pure function, unit-tested: the audio files directly in one
      subfolder make an Incoming album when there are at least 2; a lone file in a folder
      stays single; files directly in the import folder are never grouped; disc subfolders
      under one parent make one Incoming album (by folder name `CD1`, `CD 2`, `Disc 1`,
      `Disc 2`, any case, or sibling folders that each hold one different disc tag, the
      Scattered rule in `bears.core.library.grouping`).
- [x] An album still being copied grows: a file the watcher notices later joins its folder's
      Incoming album.
- [x] The Incoming album is stored (a table or a column on the Incoming track, the
      implementer's choice; Alembic migration), so later tickets can add the user's grouping
      by hand and their choices to it.
- [x] `GET /api/importer/pending` (or a sibling endpoint) tells the page which Incoming tracks
      belong to which Incoming album, with the folder.
- [x] The list: one box per Incoming album with its members always shown, then **Single
      tracks**. A member opens today's review; Accept or Reject of a member works as today.
      An Incoming album left with one member shows it under Single tracks.
- [x] "Incoming album" is a UI label (GLOSSARY.md); `scripts/check-glossary-copy` passes.
- [x] Smoke: the smoke server's import folder holds a folder of 3 files and 2 loose files;
      the list shows one Incoming album box and two single tracks.
- [x] The full pre-commit hook passes.
