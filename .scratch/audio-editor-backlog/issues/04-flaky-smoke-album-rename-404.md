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

**Status:** needs-triage

Seen on 2026-12-24 at commit `8cb9af0` (and `0ca5832` staged on top), while committing the
`/manual-test` seed for `.scratch/audio-editor/`:

```
smoke: FAILED (1 failure(s), 186 checks passed)
  ✗ library edit album › /library › renaming the album asks first, then saves and keeps it open: console error: Failed to load resource: the server responded with a status of 404 (Not Found)
```

Runs: the hook (failed), the hook again (failed), `scripts/smoke-check` alone at `8cb9af0` with the
seed changes stashed (failed), `scripts/smoke-check` with the location
logging added (passed), the hook a third time (passed).
