# 19: The Library edit engine: PID verdicts, all-or-nothing, Pending moves, Undo

**What to build:** One core runner every Library edit goes through: it computes the PID verdicts,
saves each file's "before", applies the change to every file or none, moves files only after
Navidrome has rescanned (Pending moves), and records one Undo entry. Backend only, plus a
Navidrome scan-status call.

**Blocked by:** 13 (Core Library tables and the incremental Library scan)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: stories 20–22, 27. Decisions: ticket 04 (all points), ticket 05 points 2, 7–8, 10 (audio
set aside, Pending move blocks), ticket 10 points 4–6, 7, 11.

## Agent Brief

**Summary:** Add `bears.core.library_edits`, the deep module behind every Library edit (issues
20–26, 31, 32), so no edit writes files itself.

**Current behavior:**
- `core/tags.py`: `pid_impact(path, proposed, track_expr=None, album_expr=None) -> PidImpact`,
  `replacement_pid_impact(...)`, `write_tags`, `read_tags`. `core/files.py`: `atomic_move`,
  `atomic_write_bytes`.
- `core/navidrome_client.py`: `NavidromeClient` with `ping` and `start_scan` only (Subsonic
  `startScan`). The importer triggers a scan after Accept and ignores failures
  (`service.py`: "Navidrome rescan trigger failed (non-fatal)").
- `docs/navidrome-pid.md` (the retag + move landmine): never retag and move the same file before
  Navidrome has scanned in between.

**Desired behavior:**
- **Input**: an edit = a kind/label ("Edit track", "Edit album", "Gather", …) + a list of per-file
  changes: new tags (a `TrackTags` diff), new path, replacement audio (a file to swap in; the old
  one is set aside), and/or a cover change (new Embedded cover bytes or cleared; or a Folder cover
  file written/replaced in a folder, the previous image kept for Undo). Cover changes skip the PID
  check (issue 23 uses them). Target paths for tag changes come from the layout template
  (`library.layout_template` setting, `core.library_layout.render_library_path`) when the edit
  asks for it.
- **Preview** (no writes): per file the PID verdict (`pid_impact`), old → new path, clashes
  (target exists and isn't the file itself), and an overall verdict: "doesn't change" / "changes"
  / "unknown", with plain-words messages built in the backend ("the album's star moves to the new
  album"; "this track leaves *<album>* and becomes its own album" when one track's album fields
  change). Clashes block.
- **Apply**: refused while the first Library scan hasn't completed, while any file in the edit has
  a Pending move, or when a clash exists. If the verdict isn't "doesn't change", the caller must
  pass the confirmation the preview returned. Saves each file's tags, path, mtime/size first;
  marks the files in use (the scan skips them, issue 13); writes tags to every file; if any write
  fails, restores the files already written and reports the failure. Then `register_file` each.
- **Pending moves**: when tags changed and the path changes, the move waits: wait for any running
  Navidrome scan to finish, call `start_scan`, poll `get_scan_status` (Subsonic `getScanStatus`,
  new) every 2 s until not scanning, then move. Just before moving, re-check the file: gone or tags
  differing from what Bears wrote → move dropped and recorded "not moved: changed outside Bears".
  A path change with no tag change moves at once. Navidrome not configured
  (`settings.navidrome_username` empty) → retag and move at once. Configured but unreachable → the
  moves stay pending and retry every minute; the edit shows "waiting for Navidrome". Pending moves
  survive a restart (stored, resumed at startup). After moves: one more `start_scan`.
- **Audio replacement**: the old file is moved to a set-aside area in Bears' state dir
  (`settings.state_dir`), kept 7 days, purged by a periodic task.
- **Edit history** (core table): every applied edit with its label, time, per-file before/after
  (tags, path, set-aside audio), outcome per file (done / pending move / not moved).
- **Undo**: a new edit built from an entry's "before", going through the same preview/confirm and
  two-step move. Refused when any file no longer matches the entry's "after" ("changed outside
  Bears since this edit"); refused for audio once its set-aside file has been purged. An undone
  entry is marked undone.
- A track deleted by a scan takes its edit-history rows with it (ticket 10 point 10).

**Key interfaces:** `preview(edit) -> EditPreview`, `apply(edit, confirm=...) -> EditResult`,
`undo(entry_id)`, `list_history(limit, track_id=None)`; `NavidromeClient.get_scan_status()`.

**Acceptance criteria:**
- [x] Album-wide tag edit where the 3rd of 5 writes fails (simulated): files 1–2 are restored, none
      changed, the failure is reported
- [x] Path-changing retag: file is retagged, stays put while the fake Navidrome reports scanning,
      moves once it reports done; with no Navidrome configured it moves at once
- [x] Pending move dropped when the file was retagged outside Bears before the move
- [x] Undo round-trips tags + path; Undo refused after an outside change
- [x] Verdicts: title-only change on a file with a release track id → no confirm needed; album
      change → confirm required with the backend message
- [x] Apply refused during the first scan and on a clash
- [x] Wire test for `getScanStatus`
- [x] The full pre-commit hook passes

**Out of scope:** any UI (20 onwards).
