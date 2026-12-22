# discovery

The Playlists ListenBrainz makes for the user (Weekly Exploration, Weekly Jams, Daily Jams),
kept in Bears as their history (spec `.scratch/discovery/spec.md`). Each Playlist page marks the
tracks already In Library, previews any track, and, once something fulfils Download requests,
turns picked tracks into Download requests through `bears.core.library.download_requests`. This
module never calls the downloader or the importer directly. Deezer playlists and charts are
later slices.

Router prefix: `/api/discovery`.

## Running standalone

```
uv run uvicorn bears.main:app --reload --app-dir backend
curl localhost:8000/api/discovery/status
```

No other module needs to be enabled for this to respond. Set `BEARS_MODULE_*_ENABLED=false`
for the other four modules to confirm isolation.
