# library

The Library (see `GLOSSARY.md`): the artists, albums and tracks in the user's music folder, as
Bears knows them, and the screen for browsing and editing them: hand-editing tags and artwork (a
Folder cover via `bears.core.covers.write_folder_cover`), moving a track to another album, and
linking albums to Releases. Spec: `.scratch/library/spec.md`.
Like `importer`, every tag write or move goes through `bears.core.pid.check_pid_impact` first —
see `docs/navidrome-pid.md` for why, and the sequencing rule (retag, let a scan settle, then
move — or vice versa — rather than both at once) that avoids orphaning Navidrome favorites.

Router prefix: `/api/library`. Enable flag: `BEARS_MODULE_LIBRARY_ENABLED`.

## Running standalone

```
BEARS_LIBRARY_DIR=/tmp/bears-library-test uv run uvicorn bears.main:app --reload --app-dir backend
curl localhost:8000/api/library/status
```

Works against any library folder; doesn't require `importer`, `downloader`, or `discovery`.
