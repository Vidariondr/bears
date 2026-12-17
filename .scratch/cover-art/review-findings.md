# Cover art: code review findings (to fix on `cover-art-review`)

Correctness
1. File mode can lose art: "no art" must mean no picture at all; a back-cover-only file must not be cleared without a Folder cover.
2. Replacing the front picture must remove whatever `read_front_cover` treats as front (FRONT or OTHER fallback); other pictures stay.
3. Chosen cover recorded but unloadable at Accept → cover_warning, not silent default.
4. Embedded mode, Chosen cover write fails but existing cover kept → warning must not say "without a cover".
5. Move first, then write Folder cover / clear embedded on the library file (a failed move currently leaves a cover-only folder).
6. File mode, non-JPEG/PNG embedded cover: caption promises clearing but Accept keeps it — make caption match.
7. Band's Folder-cover preview must use the same album folder as Accept (incl. manual tag overrides).

Standards (CODING_STANDARDS.md)
8. User-facing errors leak status values / field names and say "match" — plain words.
9. No capitalised glossary terms in UI ("Folder cover" → "Image in the album folder" etc.). Service names on cover tiles are an accepted exception — note it in CODING_STANDARDS.md.
10. docs/navidrome-pid.md: note embedded pictures are in no PID expression, so cover writes are exempt from check_pid_impact.

Cleanups
11. Shared candidate-index range check; no re-parse in accept_pending; one 20 MB constant; helper for try-read_front_cover pattern; rename ChooseCoverNotAllowedError.
12. Validate `source` for kind "url" picks against an allowed set.

UI gaps (ticket 04)
13. Modal marks the currently chosen tile.
14. Incoming list thumbnail follows the Chosen cover.
