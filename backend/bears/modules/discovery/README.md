# discovery

Pulls candidate tracks for the user to curate, from two sources:
- ListenBrainz: listening-habit-based recommendations and importing Weekly Exploration playlists.
- Deezer: browsing and pulling existing playlists.

Both sources feed a shared "candidate queue" the user picks tracks from. Accepted tracks are
handed to the `downloader` module (by enqueueing a job in the shared jobs table) — this module
never calls `downloader` directly.

Router prefix: `/api/discovery`.

## Running standalone

```
uv run uvicorn bears.main:app --reload --app-dir backend
curl localhost:8000/api/discovery/status
```

No other module needs to be enabled for this to respond. Set `BEARS_MODULE_*_ENABLED=false`
for the other four modules to confirm isolation.
