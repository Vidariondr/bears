# Smoke check reference scripts

Playwright scripts that the agents wrote during `.scratch/ui-rework/` (2026-12-14). They're kept
as the starting point for issue 11. They aren't wired up: the paths in them point at a scratchpad
that no longer exists, and the importer flows rely on online matching.

- `flows.py <base-url> <out-dir>` walks every importer flow and fails on console errors or more
  than one audio player:
  - select and switch tracks, switch Candidate, play
  - manual search, manual edit
  - Accept, the 409 → Replace anyway path
  - Reject → Undo from the Recently handled modal
  - Rescan
- `states.py` mocks `/api/importer/pending` to show every Incoming track state (including error
  and Retry) and the empty importer.
- `check.py` is the theme check: switching, System following the OS, and no flash of the wrong
  theme on first paint. That last part only works against a production build (`vite preview`).
- `pages.py` screenshots every page in light/dark at 1440px and 390px and fails on horizontal
  page scroll.
- `phone_band.py`, `modal_close.py`, `theme_sync.py` and `settings_errors.py` cover the
  code-review fixes: the band on a phone, closing the modal, theme controls agreeing, and
  Settings failures.
- `api.sh` shows how the backend was started on a throwaway copy of the test data.

What these scripts taught us:
- Online matching drifts. A junk filename later matched a ZZ Top song, and a manual search turned
  "untitled 06" into Debaser. Scripts written against real matching break for reasons unrelated
  to the code.
- The error state can't be reached with real files, because the matcher catches every failure.
  Every agent ended up faking it.
