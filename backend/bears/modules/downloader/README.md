# downloader

Fetches the tracks Download requests ask for, from Soulseek (through the sibling slskd
container's REST API) or YouTube (yt-dlp, bundled), into its own downloads folder
(`BEARS_DOWNLOADS_DIR`, default `/data/downloads`), which slskd also uses as its downloads
folder and the importer doesn't watch. A finished download is moved into the import folder;
that's the whole handoff to the importer. Spec: `.scratch/downloader/spec.md`.

Router prefix: `/api/downloader`.

## slskd

`slskd.py` talks to slskd through `bears.core.http`'s `slskd` entry, which adds the base URL
(`BEARS_SLSKD_URL`) and the `X-API-Key` header (`BEARS_SLSKD_API_KEY`, the same key slskd gets as
`SLSKD_API_KEY`). `GET /api/downloader/connection` tells the Settings page whether slskd is
reachable and logged in to Soulseek.

## Download requests (from the Library and Discovery)

Requests come through `bears.core.library.download_requests`: each enqueues a `download.request`
job with `artist`, `title`, `album`, `duration` (seconds or null) and `request_id`. This module
will register that job handler (until it does, the Library and Discovery hide their download
buttons), then report back with `record_arrival(request_id, import_path)` or
`record_failure(request_id, error)`, checking `is_cancelled(request_id)` as it goes. A job that
fails marks its request failed too.
