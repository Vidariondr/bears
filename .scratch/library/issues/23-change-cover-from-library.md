# 23: Change an album's cover from the Library

**What to build:** "Change cover" on the expanded album: search, upload or paste a link (as the
importer's Change cover modal does), then write it following the Cover art mode, as an undoable
edit with no PID prompt.

**Blocked by:** 19 (The Library edit engine), 15 (The album table)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: story 24. Decisions: ticket 04 last line ("Cover changes and Separate artists never
affect a PID, so they skip the check"), ticket 06 point 3 (album actions: Change cover).

## Agent Brief

**Summary:** Reuse the importer's cover search and modal for Library albums by moving the shared
parts to core/shared.

**Current behavior:**
- Cover search lives in the importer: `backend/bears/modules/importer/cover_search.py` ("album
  covers found by searching iTunes, Deezer and the Cover Art Archive … for the Change cover
  modal"; sources swappable with `set_cover_search_sources()` for tests and the smoke check),
  exposed as `GET /api/importer/cover-search`.
- Writing covers is already core: `core/covers.py` `write_front_cover`, `clear_pictures`,
  `find_folder_cover`, `replace_folder_cover`, `write_folder_cover`, `download_cover`.
- Cover art mode: setting `library.cover_art_mode`, `"embedded"` or `"file"`
  (`core/settings_store.py`).
- Frontend: `frontend/src/modules/importer/ChangeCover.tsx` (props tied to a `PendingImport` and a
  candidate index), `CoverSearch.tsx`, `CoverUploadOrLink.tsx`, `CoverTile.tsx`, `CoverPreview.tsx`.

**Desired behavior:**
- Cover search moves to `bears.core` (module boundary: the library module can't import the
  importer); the importer's endpoint keeps working on top of it, and the library module gets its
  own `GET /api/library/cover-search`.
- The modal's presentational parts move to `frontend/src/shared/`, parameterised by a search query
  and an "apply" callback; the importer keeps its behaviour.
- Library: pick a cover → applied to the album: embedded mode writes it as each track's Embedded
  cover; file mode writes/replaces the album folder's Folder cover and clears Embedded covers (on a
  Scattered album: each folder holding the album's tracks). All-or-nothing, one Undo entry (the
  engine keeps the previous images: embedded bytes or the old folder cover file), no PID check.
- The table's cover thumbnail updates.

**Acceptance criteria:**
- [x] HTTP-seam tests for both modes: images written, Undo restores the previous cover (including
      "no cover")
- [x] The importer's cover tests and smoke checks still pass unchanged
- [x] Smoke check: change a Library album's cover with the offline fake sources
- [x] The full pre-commit hook passes

**Out of scope:** per-track covers different from the album's.
