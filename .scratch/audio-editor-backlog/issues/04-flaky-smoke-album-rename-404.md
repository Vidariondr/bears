# 04: The smoke check's album rename sometimes fails on a 404 console error

**What's wrong:** on the `audio-editor` branch the smoke step "library edit album › renaming the
album asks first, then saves and keeps it open"
(`backend/bears/tests/smoke/checks_library.py:313`) failed in 3 of 5 runs in the main checkout,
with nothing changed in between. The failure is a browser console error, "Failed to load
resource: the server responded with a status of 404 (Not Found)", so some request after the
rename hits a URL that's gone (perhaps the album's old id, since renaming the album changes it).
A failing hook blocks every commit until a retry passes. The run that logged the console
message's location (`msg.location` in `harness.py` `_watch_console`) passed, so the URL is still
unknown. Ticket 05's commit added a FLAC album ("Splices") to `scenario.py`, the only change to
the smoke data on the branch.

**Blocked by:** None

**Category:** bug

**Status:** resolved (fixed 2026-12-24)

Seen on 2026-12-24 at commit `8cb9af0` (and `0ca5832` staged on top), while committing the
`/manual-test` seed for `.scratch/audio-editor/`:

```
smoke: FAILED (1 failure(s), 186 checks passed)
  ✗ library edit album › /library › renaming the album asks first, then saves and keeps it open: console error: Failed to load resource: the server responded with a status of 404 (Not Found)
```

Runs: the hook (failed), the hook again (failed), `scripts/smoke-check` alone at `8cb9af0` with the
seed changes stashed (failed), `scripts/smoke-check` with the location
logging added (passed), the hook a third time (passed).

## Comments

**Cause (2026-12-24):** logging every Library response during a failing run showed three
PATCHes where the step makes two:

```
HTTP 4901.97 200 PATCH /api/library/albums/7      # Save 1 change: the preview
HTTP 4902.15 200 PATCH /api/library/albums/7      # Save anyway: saved; the album is now id 8
HTTP 4902.17 404 PATCH /api/library/albums/7      # the live preview's timer, typed 300 ms earlier
```

`AlbumModal`'s live preview waits `PREVIEW_DELAY_MS` (300 ms) after typing. When Save and Save
anyway finished inside that wait, the preview still fired, against the renamed album's old id. It
predates the audio editor (Library ticket 22); the smoke check simply clicked fast enough about
half the time. Not a lost album: the rename had saved.

**Fix:** the live preview doesn't run, and a waiting one is cancelled, while a save is under way
(`busy` or `confirming`). Four smoke runs in a row passed after it, each with the two PATCHes
only. `TrackModal` and `RenameArtistModal` have the same live preview but can't hit this: a
track keeps its id when edited, and Rename waits for its preview.
