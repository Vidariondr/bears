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

## Download requests (from the Library)

The Library asks for single tracks through `bears.core.library.download_requests`: each request
enqueues a `download.request` job with `artist`, `title`, `album`, `duration` (seconds or null)
and `request_id`. This module will register that job handler (until it does, the Library hides
Redownload and Find download), then report back with `record_arrival(request_id, import_path)`
or `record_failure(request_id, error)`, checking `is_cancelled(request_id)` as it goes. A job
that fails marks its request failed too.
