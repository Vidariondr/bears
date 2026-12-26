# 06: One cover for every member of an Incoming album

**What to build:** the album panel's band shows the cover Accept album gives every member, with
**Change cover**, and Accept album writes it by the Cover art mode, as single tracks do today.
Spec: `.scratch/album-review/spec.md` (Decisions "One cover for every member"; Layout "The album
panel": the caption gives resolution and action, never the source).

**Blocked by:** 03

**Status:** resolved (implemented 2026-12-26; manual check pending)

- [x] The default cover is the first that exists: a Chosen cover the user picked for the
      Incoming album; a cover image in the dropped folder itself (`cover.*`, `folder.*`,
      `front.*`, any case, JPEG/PNG); the chosen album Candidate's cover; the first member's
      Embedded cover.
- [x] The caption is resolution and action only ("1000×1000 · will embed", "· kept", "· will
      replace album cover"), never the source.
- [x] **Change cover** opens today's modal for the Incoming album, with the dropped folder's
      image as one more tile; the pick is stored with the Incoming album and survives reloads.
- [x] Accept album writes the one cover to every member (embedded mode) or as the album's Folder
      cover once (file mode), with today's rules (`bears.core.covers`); a failed cover never
      blocks Accept album and its warning is shown once, not per file.
- [x] HTTP-seam tests for each default in order, and for both Cover art modes.
- [x] The full pre-commit hook passes.
