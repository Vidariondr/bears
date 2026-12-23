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
min, max pairs of signed bytes at 100 per second, channels folded into one, decoded by ffmpeg.

Saving (`POST /tracks/{id}/trim`, `trim.py`) checks the cut (422: under 1 s left, fades that
don't fit, out of range, nothing changed), then renders it with ffmpeg into a scratch file under
`<state>/audio-editor/render/` (outside the music folder; removed whatever happens): same
container and extension, sample-accurate `atrim`, `afade curve=qsin` fades, no ffmpeg metadata,
and the same codec, sample rate, channels and bit depth (`_encode_args` holds every format's
settings; lossless only so far). The original's whole tag block is copied onto it, every frame,
field and picture in the format's own container (ID3, also WAV/AIFF's ID3 chunk; Vorbis
comments and FLAC pictures; MP4 atoms), since the edit engine only writes Bears' own fields.
Track gain is measured again and written with `bears.core.replaygain` (album gain stays as
copied). Then `replace_track_audio(track_id, new_file, label)` swaps it in: a Library edit
through the edit engine's audio replacement. The file keeps the track's path, its tags are
already the track's (so nothing is rewritten, and no PID check is needed: no PID tag changes,
no move, ReplayGain is exempt), `new_file` is moved in, the old audio is set aside for 7 days,
and the edit shows in Recent edits with Undo (`POST /edits/{entry_id}/undo` is the same Undo,
for the editor's "Trimmed" notice). The label says what was done, e.g. "Trim: 0:04.2 off the
start, 3 s fade out" (Recent edits shows it as is). It raises `EditRefused` (a Pending move,
changed outside Bears: 409) or `EditFailed` (nothing changed: 500) like any edit.

## Running standalone

```
uv run uvicorn bears.main:app --reload --app-dir backend
curl localhost:8000/api/audio-editor/status
```

Requires `ffmpeg` on PATH (provided by the project's `flake.nix` dev shell). No dependency on
any other module.
