# slskd REST API (slskd 0.26.2.0)

Recorded 2026-12-22 through Bears' own client (`bears.modules.downloader.slskd`) with
`BEARS_SLSKD_URL` pointing at a throwaway slskd container (`slskd/slskd:0.26.2`, API key set,
`SLSKD_DOWNLOADS_DIR=/data/downloads`).

`server_logged_out.json` came from a slskd with no Soulseek account (ticket 01); the rest from one
logged in to Soulseek with a throwaway account (ticket 02), searching for a track from the maintainer's own music,
"a-ha Take On Me".

The issue #31 files were seen at triage on 2026-12-31 against slskd 0.26.2.0 (`slskd/slskd:latest`,
a throwaway account), each asking one peer for one file twice with the body `enqueue_download`
sends, and written from the replies quoted in the issue: peer names are `peer`, and the parts of
ids and timestamps the issue left out are made up.

The issue #51 files were recorded on 2027-01-01 through Bears' own client against a throwaway
`slskd/slskd:0.26.2` behind the maintainer's VPN container: first with no Soulseek account
(never logged in), then with the throwaway account, disconnecting it (`DELETE /api/v0/server`)
right after a search started and connecting again (`PUT /api/v0/server`).

| File | Request |
|---|---|
| `server_logged_out.json` | `get_server_state()`: `GET /api/v0/server` |
| `search_started.json` | `start_search("a-ha Take On Me")`: `POST /api/v0/searches` |
| `search_complete.json` | `get_search(id)` once `isComplete` (8 s later; 250 responses) |
| `search_responses.json` | `search_responses(id)`: `GET /api/v0/searches/{id}/responses`, trimmed to the first 3 responses and each one's first 3 files |
| `enqueue_batch.json` | `POST /api/v0/transfers/downloads/batches` with `{username, files: [{filename, size}], options: {destination}}`, the body `enqueue_download` sends (sent with curl: `enqueue_download` returns only the transfer) |
| `transfer_queued_remotely.json` | `get_transfer(username, id)`: `GET /api/v0/transfers/downloads/{username}/{id}`, waiting in the peer's queue |
| `transfer_inprogress.json` | the same transfer, started |
| `transfer_completed_succeeded.json` | the same transfer, finished (28 MB in 2 s) |
| `search_responses_akon_bananza.json` | ticket 03: `search_responses(id)` for "Akon Bananza" (250 responses, 707 files), trimmed to 6 peers' files chosen for the rule's cases (the album version, a remix, an instrumental, a "Clean Edit", an "Xtendz" extended mix, an "@carepear" tag) |
| `search_responses_i_wanna_love_you.json` | ticket 03: for "Akon, Snoop Dogg I Wanna Love You" (200 responses, 642 files), trimmed to 3 peers: the "(remix)" FLAC, a karaoke file, the original with and without a length |
| `search_responses_hello.json` | ticket 03: for "Hello" (250 responses, 7564 files), trimmed to 3 peers: Adele's "Hello" in two folders, Klaypex's and Eldredge Jackson's |
| `search_responses_adele_hello.json` | ticket 03: for "Adele Hello": no responses at all (`[]`; twice, `Completed, TimedOut`) |
| `transfer_completed_rejected.json` | another peer's transfer, turned down by the peer (`exception`: "Transfer rejected: Too many megabytes") |
| `enqueue_already_in_progress.json` | issue #31: the enqueue `POST` again for a file whose first transfer from that peer is still open (`InProgress`): `200`, no transfers, one `"Skipped: Already in progress"` failure; the first transfer runs on unchanged |
| `transfer_rejected_finished.json` | issue #31: the enqueue again once the first transfer had finished (`201`, a new transfer): the peer turns it down within a second (`exception`: "Transfer rejected: Finished"), and slskd marks the earlier, successful transfer `removed: true` |
| `server_logged_in.json` | issue #51: `get_server_state()` from the slskd logged in to Soulseek |
| `server_disconnected.json` | issue #51: `get_server_state()` right after `DELETE /api/v0/server` |
| `search_refused_logged_out.json` | issue #51: `start_search(text)` while slskd isn't logged in: `409` with this body. The same while it's connecting again, with `(currently: Connecting)`; it took slskd about 2 s to log in again |
| `search_disconnected_midway.json` | issue #51: `get_search(id)` for "Lovesong", disconnected right after the search started: complete at once, `Completed, Errored`, and `search_responses(id)` answers `[]` |
| `search_complete_adele_lovesong.json` | issue #51: `get_search(id)` for "Adele Lovesong" while logged in: `Completed, TimedOut` after 15 s with no responses (`[]`), as "Adele Hello" (ticket 03); "Lovesong" found 250 right after. So the "0 of 0 files for 'Adele Lovesong'" in #50's log needn't mean slskd was logged out |
| `enqueue_refused_logged_out.json` | issue #51: the enqueue `POST` while slskd isn't logged in: `500` with this body |
| `peer_downloads.json` | issue #31: `GET /api/v0/transfers/downloads/{username}`, a peer's downloads, with one open transfer: grouped by the peer's folder, each transfer without a local destination. `404` with an empty body when slskd holds none from that peer |

Seen for real, not saved as files:
- A missing or wrong key: `401` with an empty body.
- A finished transfer's file lands at `<SLSKD_DOWNLOADS_DIR>/<options.destination>/<the remote
  file name>` (e.g. `bears-1-1/01 - Take On Me.mp3`). No transfer reply says so: the
  Transfer has no local path field in 0.26.2.
- Another failure: `"Completed, Aborted"` with `exception` "Transfer aborted: the remote size of
  9227049 does not match expected size 9867102", after 2 minutes in `"Queued, Remotely"`.
- Enqueueing from a user who isn't online: `404` with the body
  `"User nobodyhere-zz81731 appears to be offline"`.
- Enqueueing from a peer slskd couldn't reach in time (issue #31's triage, #46's log): `500`
  with the body `"The wait timed out after 5000 milliseconds"`; asked again, the same peer often
  accepts. The fake answers it for `FakeSlskd.not_answering`.
- `DELETE /api/v0/transfers/downloads/{username}/{id}?remove=true`: the transfer then still
  answers `GET`, with `"removed": true`. `DELETE /api/v0/searches/{id}` a second time: `404`.
- A file's `extension` is often `""` (the file name still has one), and `bitRate`/`bitDepth`/
  `length` are left out when the peer's client doesn't report them.
