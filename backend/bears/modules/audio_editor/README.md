# audio_editor

Lets the user trim excess (dead air, false starts, bad splices) from a track with ffmpeg, then
writes the result back via `bears.core.files`. Shares the PID-safety rule with `tag_editor`:
trimming rewrites the audio stream but shouldn't need to touch any PID-contributing tag, so it's
normally safe — but it must still run through `bears.core.pid.check_pid_impact` if it's bundled
with any tag change (e.g. re-deriving duration-dependent tags).

Router prefix: `/api/audio-editor`.

## Running standalone

```
uv run uvicorn bears.main:app --reload --app-dir backend
curl localhost:8000/api/audio-editor/status
```

Requires `ffmpeg` on PATH (provided by the project's `flake.nix` dev shell). No dependency on
any other module.
