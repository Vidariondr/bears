# 05: Edit tags on the chosen Release, or Tag by hand when no Release fits

**What to build:** two ways to change what Accept album writes. **Edit tags** (beside the Tracks
heading) keeps the chosen Release and changes a few of its tags; **Tag by hand** (the last row
under Release) drops Releases altogether for a hand-filled form. Spec:
`.scratch/album-review/spec.md` (Decisions "Edit tags", "Separate artists of an edited track",
"Tag by hand"; Layout "Edit tags"). Layout: the prototype's Edit tags and Tag by hand (branch
`prototype/incoming-album`, `/importer?variant=D`, the Drive soundtrack); rewrite, don't copy.

**Blocked by:** 03

**Status:** resolved (implemented 2026-12-26; manual check pending)

- [x] **Edit tags:** the album fields become a form (Album, Album artist, Year, Genre, Separate
      album artists); each track row gets inputs labelled **Title**, **Artist** and **Separate
      artists**, aligned, with the highlighted credit under them updating as the user types.
      Changed fields are outlined; the band counts them ("2 tags edited"); **Undo my changes**
      and **Done** replace Edit tags while editing.
- [x] The edits are stored with the Incoming album and lie over the Release's tags at Accept
      album; the Release's MusicBrainz ids (album id, recording and release track ids) stay.
- [x] An edited Artist drops the Release's Separate artists for that track (Navidrome's split
      applies) unless **Separate artists** is filled; names are separated by ";", empty means
      Navidrome splits it. The same for the album artist and Separate album artists.
- [x] Choosing another Release while there are edits asks "Drop your 2 edits?" first.
- [x] **Tag by hand:** a form for the album-wide fields (Album, Album artist, Year, Genre) and
      one row per file with track number, Title, Artist and Separate artists, prefilled from
      the file's tags and its best Candidate; track numbers default to the files' order (track
      tag, else file name); disc numbers from the disc subfolder when there is one. Accept
      album is enabled once every row has a title and a track number and no two rows share a
      disc + track number.
- [x] A member's detail ("Will be") shows the edited values, not the Release's.
- [x] HTTP-seam tests: an edited title and artist reach the files with the Release's ids kept;
      an edited artist with and without Separate artists; Tag by hand writes no MusicBrainz ids.
- [x] Vitest for the Separate artists text ↔ list.
- [x] The full pre-commit hook passes.
