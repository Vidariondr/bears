# 14: Accept registers its track in the Library

**What to build:** When the importer accepts an Incoming track, the track appears in the Library
tables at once (and a replaced library file is updated), instead of waiting for the next scan.

**Blocked by:** 13 (Core Library tables and the incremental Library scan)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: `.scratch/library/spec.md`. Decision: ticket 10 point 6.

## Agent Brief

**Summary:** Call `bears.core.library.register_file` at the end of a successful Accept.

**Current behavior:** `accept_pending` in `backend/bears/modules/importer/service.py` (around line
570) writes tags, applies ReplayGain, `atomic_move(source_path, target.path)`, applies the cover,
commits the row, then triggers a Navidrome scan. Nothing tells the Library.

**Desired behavior:**
- After the move and the cover step (the cover may change the file in embedded mode), the importer
  calls `register_file(target.path)`; with a Folder cover written, the album row reflects it once
  issue 23 shows covers (no extra work here).
- A Replace (target existed) updates the existing track row, keeping its id.
- A failure to register is logged and doesn't fail the Accept (the next scan catches it up).
- Module boundary: the importer imports only `bears.core.library`.

**Acceptance criteria:**
- [x] HTTP-seam test: Accept an Incoming track → the Library tables contain it immediately, in the
      right album; a following scan reports 0 added, 0 changed
- [x] Replace keeps the track id
- [x] The full pre-commit hook passes

**Out of scope:** Library Candidates (29); Accept updating Download requests (31).
