# downloader

Fetches audio via the sibling slskd container (Soulseek) or bundled yt-dlp, and writes finished
files into the shared import-folder mount. That's the entire handoff to `importer` — this
module never imports from or calls into `importer` directly, it just writes files where the
importer's watcher will see them.

Router prefix: `/api/downloader`.

## Running standalone

```
uv run uvicorn bears.main:app --reload --app-dir backend
curl localhost:8000/api/downloader/status
```

Requires a reachable slskd instance for Soulseek downloads (see `docker-compose.yml`); the
yt-dlp path has no external service dependency.
