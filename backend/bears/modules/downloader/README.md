# downloader

Fetches the tracks Download requests ask for, from Soulseek (through the sibling slskd
container's REST API) or YouTube (yt-dlp, bundled), into its own downloads folder
(`BEARS_DOWNLOADS_DIR`, default `/data/downloads`), which slskd also uses as its downloads
folder and the importer doesn't watch. A finished download is moved into the import folder;
that's the whole handoff to the importer. Spec: `docs/specs/downloader.md`.

Router prefix: `/api/downloader`.

## How a request runs

- `admit.py`: the `download.request` job handler (registered in `main.py` behind the module
  flag). It only stores a `downloader_requests` row in state `queued`; registering it is what
  makes the Library and Discovery offer downloads.
- `supervisor.py`: started and stopped with the app; runs as many requests at once as the
  Downloads at once setting says (`user_settings.py`), each through the Download sources in the
  order the setting gives (`SOURCES`, `user_settings.source_order`), then sends the file
  (`delivery.py`: into the import folder, `record_arrival`) or fails it (`record_failure`). A
  request that reaches YouTube waits for a Pick without a slot. Unfinished requests pick up again
  after a restart.
- `soulseek_search.py`: search slskd (then the title alone when nothing qualifies), keep the
  files that qualify (name, near-miss versions, length, quality range, artist in the path) and
  rank them. Its `search_text` (`artist title` without credits, bracketed parts or a dashed
  suffix) is YouTube's search text too. `quality.py`: the quality scale a file is placed on; the
  range is in `user_settings.py`, edited through `GET/PUT /api/downloader/settings/quality`.
- `soulseek.py`: the transfer loop over those files, moving on when one fails or is stuck, up to
  5 Soulseek tries or 20 files asked (each attempt row's `outcome_kind` says whether it was a
  try; a peer that didn't answer in time is asked once more at the end), skipping files an
  earlier request for the same target tried. Each attempt finishes into its own folder,
  `<downloads>/bears-<request>-<attempt>/`, because slskd's replies don't give a finished file's
  local path. An attempt stopped after slskd took it but before its transfer id was stored
  resumes from what slskd has (the file in its folder, else the peer's open transfer of that
  file, `slskd.peer_downloads`) before asking the peer again: slskd answers a second ask of an
  open transfer with "Skipped: Already in progress" (`slskd.AlreadyInProgress`), and a peer turns
  a file it already sent down.
- `verification.py`: each finished Soulseek file is fingerprinted (fpcalc, swappable with
  `set_fingerprinter`) and looked up on AcoustID; confirmed by the recording MBID or the artist
  + title. A file that isn't stays in its folder as an Unverified download (`downloader_unverified`)
  and the transfer loop tries the next file. Let through sends one and ends the request; Discard
  deletes it. Ending a request any way deletes its leftovers (`store.finish`). When every source
  runs out with some left, the request waits in state `ran-out` (no slot) until the user decides;
  the last Discard fails it (with YouTube still to come, the request reaches it instead). The page
  plays one through `GET /requests/{row}/unverified/{id}/audio` (`service.unverified_file`: only
  that request's file, still inside the downloads folder; Range support for seeking). No
  AcoustID user key (`BEARS_ACOUSTID_USER_KEY`), or one AcoustID refuses: nothing is checked, and
  `GET /connection` says why.
- `youtube.py`: the YouTube step. On reaching YouTube: search YouTube Music, top up from plain
  YouTube, store the options, Waiting for a pick (core `record_waiting`). `pick` (an option or a
  pasted link) stores the video as the current attempt and queues the request; the step then
  fetches it and sends it on unchecked (`Downloaded(picked=True)`). A failed fetch goes back to
  waiting with the error. `youtube_port.py` is the port (`set_youtube` swaps it in tests);
  `ytdlp.py` the real one, yt-dlp as a library (needs deno, which the image and dev shell have).
- `pasted.py`: the Downloader page's paste box (`POST /paste`, `POST /paste/playlist`). A video
  link is read (`youtube_port.video`) and becomes a core `request_pasted` (origin `pasted`,
  `video_url` in the job's payload); the paste calls `admit` itself before it returns, so the
  page lists the request at once (its job then finds it admitted; a duplicate row from the two
  racing counts as admitted), storing its video as the current attempt, and the
  supervisor runs only the YouTube step for it, whatever the source order (no search, no
  Verification). A playlist is read flat (`youtube_port.playlist`) and comes back as counts to
  confirm, then one request per video. `video_names.py`: its artist and title (track + artist
  fields, else the title split at " - ", else the channel) and the `Artist - Title.<ext>` file
  name the fetched file is renamed to. `youtube.pasted_link` tells a video, a playlist and a
  refused Mix apart.
- `steps.py`: what a source's step returns, and the cancellation check (`is_cancelled`, or
  Cancel on the page) made between calls and on each progress poll.
- `clock.py`: the injectable clock (`set_clock`), for the polls' waits and the stuck timeout.
- `models.py`: the tables (requests, attempts, Unverified downloads) and the request states.
- `service.py`: the Downloader page's sections, the nav badge's Needs you count, Cancel, Try
  again, Let through, Discard and Pick.

## slskd

`slskd.py` talks to slskd through `bears.core.http`'s `slskd` entry, which adds the base URL
(`BEARS_SLSKD_URL`) and the `X-API-Key` header (`BEARS_SLSKD_API_KEY`, one of the keys in slskd's
`web.authentication.api_keys`). slskd runs one search POST and one enqueue POST at a time (429 otherwise), so
those take turns. Recorded replies: `tests/fixtures/http/slskd/`. `GET /api/downloader/connection`
tells the Settings page whether slskd is reachable and logged in to Soulseek.
