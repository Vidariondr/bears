# 16: Shared floating preview player

**What to build:** The app's one audio player moves out of the importer into `frontend/src/shared/`
and gains a floating-window form the Library uses: play buttons on track rows open a small window
(bottom right) with play/pause, seek and volume.

**Blocked by:** 15 (The album table)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: story 9. Decision: ticket 06 point 5; map Notes ("Preview playback only, sharing the one
app audio player").

## Agent Brief

**Summary:** Make the audio player a shared piece used by both the importer and the Library, and
stream Library tracks for it.

**Current behavior:**
- `frontend/src/modules/importer/AudioPlayer.tsx`: "Play/pause, seek and volume for an Incoming
  track"; remembers volume in `localStorage` under `bears.importer.volume` (wrapped in try/catch:
  "Private mode or blocked storage: volume just won't be remembered").
- The smoke harness fails on more than one audio player on a page
  (`backend/bears/tests/smoke/harness.py:2`, `"{n} audio players on the page"`).

**Desired behavior:**
- The player component lives in `frontend/src/shared/`; the importer uses it from there, behaving
  as today.
- Volume is remembered app-wide under one key (read the old `bears.importer.volume` once as the
  initial value so users keep their setting).
- **Library**: each track row (and later the track modal, issue 20) has a play button. Pressing it
  opens the floating player window (bottom right, above content, `✕` to close), playing that track;
  pressing another track's play button switches it. The window survives closing the modal and
  collapsing the album. Shows title and artist.
- Never two `<audio>` elements: one player per page.
- Backend: `GET /api/library/tracks/{id}/audio` streams the file with HTTP range support (as the
  importer's playback endpoint does), only for files inside `library_dir`.

**Acceptance criteria:**
- [x] Range request test for the Library audio endpoint; a track id whose file vanished is 404
- [x] Smoke check: play a Library track, open another, still one audio player; importer playback
      still works
- [x] The full pre-commit hook passes

**Out of scope:** playlists, queueing, anything beyond previewing one track.
