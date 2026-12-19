# 32: Send to audio editor (link and in-place audio replace)

**What to build:** "Send to audio editor" in the track modal opens `/audio-editor?track=<id>`; a core
API lets the (future) audio editor replace a Library track's audio in place as an undoable Library
edit.

**Blocked by:** 20 (Track modal), 19 (The Library edit engine)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: story 31. Decision: ticket 05 points 1–3, 10.

## Agent Brief

**Summary:** The trimming handoff contract, without building the audio editor.

**Current behavior:** `audio_editor` is a stub module (router + stub page). Its README says it
"writes the result back via `bears.core.files`" and shares the PID-safety rule.

**Desired behavior:**
- Track modal footer: "Send to audio editor", a link to `/audio-editor?track=<library track id>`,
  hidden when `BEARS_MODULE_AUDIO_EDITOR_ENABLED` is false.
- Core API (`bears.core`): `track_for_editing(track_id)` → path + whether it's editable (false with
  "waiting for Navidrome to rescan" while the track has a Pending move, so the editor opens
  read-only); `replace_track_audio(track_id, new_file, label="Trim")` → an edit through the engine's
  audio replacement: same path, tags untouched, no PID check, old file set aside 7 days, Undo in
  Recent edits, `register_file` afterwards.
- The audio editor module's README documents this contract (one paragraph).

**Acceptance criteria:**
- [ ] Tests on the core API: replace keeps path and tags, Undo restores the original audio;
      refused during a Pending move
- [ ] The link is absent when the audio editor module is disabled
- [ ] The full pre-commit hook passes

**Out of scope:** the trimmer UI; trimming Incoming tracks.
