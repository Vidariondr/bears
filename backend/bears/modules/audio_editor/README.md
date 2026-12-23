# audio_editor

Lets the user trim excess (dead air, false starts, bad splices) from a track with ffmpeg, then
writes the result back via `bears.core.files`. Shares the PID-safety rule with `library`:
trimming rewrites the audio stream but shouldn't need to touch any PID-contributing tag, so it's
normally safe — but it must still run through `bears.core.pid.check_pid_impact` if it's bundled
with any tag change (e.g. re-deriving duration-dependent tags).

Router prefix: `/api/audio-editor`.

## Editing a Library track

The Library's track modal links to `/audio-editor?track=<library track id>` (only while this
module is enabled; `GET /api/modules` says so). The editor asks
`bears.core.library_edits.track_for_editing(track_id)` for the file: its path, and `editable`
false with a `reason` ("Waiting for Navidrome to rescan") while the track has a Pending move, so
the editor shows the reason instead of opening it (and the modal's link is disabled); None for
an unknown id (`GET /tracks/{id}` is 404). The waveform comes from `GET /tracks/{id}/peaks`:
min, max pairs of signed bytes at 100 per second, channels folded into one, decoded by ffmpeg. To save, it writes the trimmed audio to a
file of its own (same format, outside the music folder) and calls
`replace_track_audio(track_id, new_file, label="Trim")`: a Library edit through the edit
engine's audio replacement. The file takes the track's path, the track's tags are written onto
it unchanged (so no PID check is needed), `new_file` is moved in, the old audio is set aside for
7 days, the edit shows in Recent edits with Undo, and the track is re-registered afterwards. It
raises `EditRefused` (e.g. during a Pending move) or `EditFailed` (nothing changed) like any
edit.

## Running standalone

```
uv run uvicorn bears.main:app --reload --app-dir backend
curl localhost:8000/api/audio-editor/status
```

Requires `ffmpeg` on PATH (provided by the project's `flake.nix` dev shell). No dependency on
any other module.
