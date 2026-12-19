# 30: Download requests: Redownload and Find download (Library side)

**What to build:** A core table of Download requests and the `download.request` job contract; the
Library's Redownload (track modal), Find download (Missing track row) and Find all missing (album)
actions; the request states on rows.

**Blocked by:** 20 (Track modal), 17 (Release links, cached tracklists and Missing tracks)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: stories 28–30. Decisions: ticket 05 points 5–6, 9; ticket 07 points 1, 3–7 (term
**Download request**).

## Agent Brief

**Summary:** The Library creates Download requests and shows their state; the downloader (not built)
will fulfil them through a small core API.

**Current behavior:** The downloader is a stub module; nothing registers a handler for
`download.request`. `JobQueue._run_once` fails a job with no handler: `"no handler registered for
job type '…'"`.

**Desired behavior:**
- **Core table** (`bears.core`): request id, target (Library track id **or** Library album id +
  release track id), status (`requested`, `arrived`, `failed`, `closed`, `cancelled`), arrived file
  path (in the import folder), error, timestamps.
- **Job**: creating a request enqueues `download.request` with the search text: artist (for a
  Missing track: the tracklist's track artist, else album artist), title, album, duration, request
  id. One request = one track.
- **Core API for the downloader**: `record_arrival(request_id, import_path)`,
  `record_failure(request_id, error)`, `is_cancelled(request_id)`. A failed job also marks its
  request `failed`. The importer looks a request up by arrived path (issue 31).
- **Availability**: the actions show only when the downloader module is enabled **and** a
  `download.request` handler is registered (none is today, so the buttons are hidden in the real
  app until the downloader exists; tests and the smoke check register a fake handler).
- **Redownload** (track modal footer): creates a request for the track; the track row shows
  "Redownload requested".
- **Find download** (Missing track row) and **Find all missing (N)** (album actions; N per-track
  requests).
- **Row states**: "Download requested" → "Waiting in import" (links to the importer, once
  arrived) → closes; "Download failed" with Retry (a new request). After a close by Reject, a
  Missing track is plain Missing again with "Find download"; a Library track shows nothing.
- **Missing track goes away first** (filled by another Accept, album relinked or unlinked): the
  request is `cancelled`; a not-yet-arrived job is asked to cancel (issue 13's cancel).
- **Library track removed** (outside or by scan): its open request is cancelled (ticket 10 point
  10).

**Acceptance criteria:**
- [x] HTTP-seam tests with a fake `download.request` handler: Redownload and Find download create a
      request and a job with the right search text; Find all missing makes N; a failed job shows
      "Download failed" and Retry makes a new request; filling the Missing track another way
      cancels the request
- [x] With no handler registered, the actions are absent from the API's album/track payload
- [x] The full pre-commit hook passes

**Out of scope:** the downloader itself; what the importer does with an arrived file (31).
