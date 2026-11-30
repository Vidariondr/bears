# importer

Watches the import-folder mount for new files, matches them against AcoustID, MusicBrainz,
iTunes, and Deezer (via `bears.core.metadata_apis`), checks whether the track fits an existing
album before creating a new one, and waits for the user to manually accept the proposed tags.
Before committing a tag write or file move, it calls `bears.core.pid.check_pid_impact` and
surfaces a warning if the change would alter the track's/album's Navidrome PID.

Router prefix: `/api/importer`.

## Running standalone

```
mkdir -p /tmp/bears-import-test
BEARS_IMPORT_DIR=/tmp/bears-import-test uv run uvicorn bears.main:app --reload --app-dir backend
curl localhost:8000/api/importer/status
```

Drop a file into `BEARS_IMPORT_DIR` to exercise the watcher without running `tag_editor`,
`audio_editor`, or `discovery`.
