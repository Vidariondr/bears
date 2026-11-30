# tag_editor

Lets the user browse the library, pick a track, move it to another album, hand-edit tags and
artwork (writing `cover.jpg` via `bears.core.files.write_cover_jpg`), and look up genres etc.
Like `importer`, every tag write or move goes through `bears.core.pid.check_pid_impact` first —
see `docs/navidrome-pid.md` for why, and the sequencing rule (retag, let a scan settle, then
move — or vice versa — rather than both at once) that avoids orphaning Navidrome favorites.

Router prefix: `/api/tag-editor`.

## Running standalone

```
BEARS_LIBRARY_DIR=/tmp/bears-library-test uv run uvicorn bears.main:app --reload --app-dir backend
curl localhost:8000/api/tag-editor/status
```

Works against any library folder; doesn't require `importer`, `downloader`, or `discovery`.
