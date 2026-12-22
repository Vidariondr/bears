# downloader

Fetches the tracks Download requests ask for, from Soulseek (through the sibling slskd
container's REST API) or YouTube (yt-dlp, bundled), into its own downloads folder
(`BEARS_DOWNLOADS_DIR`, default `/data/downloads`), which slskd also uses as its downloads
folder and the importer doesn't watch. A finished download is moved into the import folder;
that's the whole handoff to the importer. Spec: `.scratch/downloader/spec.md`.

Router prefix: `/api/downloader`.

## How a request runs

- `admit.py`: the `download.request` job handler (registered in `main.py` behind the module
  flag). It only stores a `downloader_requests` row in state `queued`; registering it is what
  makes the Library and Discovery offer downloads.
- `supervisor.py`: started and stopped with the app; runs as many requests at once as the Downloads at
  once setting says (`user_settings.py`), each through the Download sources in order (`SOURCES`, `source_order`), then sends the
  file (`delivery.py`: into the import folder, `record_arrival`) or fails it (`record_failure`).
  Unfinished requests pick up again after a restart.
- `soulseek_search.py`: search slskd (then the title alone when nothing qualifies), keep the
  files that qualify (name, near-miss versions, length, quality range, artist in the path) and
  rank them. `quality.py`: the quality scale a file is placed on; the range is in
  `user_settings.py`, edited through `GET/PUT /api/downloader/settings/quality`.
- `soulseek.py`: the transfer loop over those files, moving on when one fails or is stuck, up to
  5 attempts, skipping files an earlier request for the same target tried. Each attempt finishes into its own folder,
  `<downloads>/bears-<request>-<attempt>/`, because slskd's replies don't give a finished file's
  local path.
- `verification.py`: each finished Soulseek file is fingerprinted (fpcalc, swappable with
  `set_fingerprinter`) and looked up on AcoustID; confirmed by the recording MBID or the artist
  + title. A file that isn't stays in its folder as an Unverified download (`downloader_unverified`)
  and the transfer loop tries the next file. Let through sends one and ends the request; Discard
  deletes it. Ending a request any way deletes its leftovers (`store.finish`). When every source
  runs out with some left, the request waits in state `ran-out` (no slot) until the user decides;
  the last Discard fails it. No AcoustID key: nothing is checked.
- `steps.py`: what a source's step returns, and the cancellation check (`is_cancelled`, or
  Cancel on the page) made between calls and on each progress poll.
- `clock.py`: the injectable clock (`set_clock`), for the polls' waits and the stuck timeout.
- `models.py`: the tables (requests, attempts, Unverified downloads) and the request states.
- `service.py`: the Downloader page's sections, the nav badge's Needs you count, Cancel, Try
  again, Let through and Discard.

## slskd

`slskd.py` talks to slskd through `bears.core.http`'s `slskd` entry, which adds the base URL
(`BEARS_SLSKD_URL`) and the `X-API-Key` header (`BEARS_SLSKD_API_KEY`, the same key slskd gets as
`SLSKD_API_KEY`). slskd runs one search POST and one enqueue POST at a time (429 otherwise), so
those take turns. Recorded replies: `tests/fixtures/http/slskd/`. `GET /api/downloader/connection`
tells the Settings page whether slskd is reachable and logged in to Soulseek.
