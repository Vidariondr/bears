# discovery

The Playlists ListenBrainz makes for the user (Weekly Exploration, Weekly Jams, Daily Jams),
kept in Bears as their history (spec `.scratch/discovery/spec.md`). Each Playlist page marks the
tracks already In Library, previews any track, and, once something fulfils Download requests,
turns picked tracks into Download requests through `bears.core.library.download_requests`. This
module never calls the downloader or the importer directly. Deezer playlists and charts are
later slices. Search (spec `.scratch/discovery-search/spec.md`) looks up tracks on Deezer
from the same page and stores nothing.

Router prefix: `/api/discovery`.

## Running standalone

```
uv run uvicorn bears.main:app --reload --app-dir backend
curl -X PUT localhost:8000/api/settings/discovery.listenbrainz_username \
  -H 'Content-Type: application/json' -d '{"value": "<a ListenBrainz username>"}'
curl -X POST localhost:8000/api/discovery/refresh     # check ListenBrainz now
curl localhost:8000/api/discovery/rows                # the home: one row per series
curl localhost:8000/api/discovery/playlists/1         # a Playlist's page
curl "localhost:8000/api/discovery/search?q=pixies"   # Search: Deezer's tracks as rows
```

No other module needs to be enabled: In Library and Library previews read the core Library
tables, and with the downloader off the Playlist page simply offers no downloads
(`downloads_available: false`). Set `BEARS_MODULE_*_ENABLED=false` for the other four modules to
confirm isolation.

Code: `listenbrainz_check.py` (the check job), `series.py` (the series and Edit rows),
`playlists.py` (home rows, Playlist page, picks, delete), `in_library.py`, `preview.py`,
`search.py` (Search on Deezer).
