# 02: Tracer bullet: a Soulseek download reaches the importer

**What to build:** a Download request from the Library or Discovery is fulfilled from Soulseek
without the user doing anything: Bears searches, downloads one file into the downloads folder,
moves it into the import folder, and the importer shows it as usual. The Downloader page
(today a placeholder) shows the request while it runs and after it ends. Matching is
deliberately simple here; ticket 03 makes it good. Spec: `.scratch/downloader/spec.md`
("Ownership and the module boundary", "Running downloads", "Downloader data", "Frontend").
Layout: prototype variant A on branch `prototype/downloader-page` (`1a299e0`); rewrite it, don't
copy it.

**Blocked by:** 01

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] The downloader registers the `download.request` handler; the handler only stores a
      downloader request row (search text, origin, state `queued`) and returns. With the handler
      registered, the Library's Redownload / Find download and Discovery's Download bar appear
      (`downloads_available`).
- [x] A downloader supervisor, started and stopped with the app, runs up to 3 requests at once
      (a constant here; ticket 04 makes it a setting). Its states follow the spec's state list.
- [x] Soulseek step: search `artist title`; take the first file whose name (without folder and
      extension) contains every word of the title (ignoring case and accents) and whose length,
      when reported, is within ±10 s of the request's duration. Enqueue the transfer, poll its
      progress (stored, shown on the page), and on completion find the file by the path slskd
      reports.
- [x] The finished file moves atomically into the import folder, keeping its name (a taken name
      gets a suffix), and the downloader calls `record_arrival`. The request is `sent`.
- [x] Nothing qualifies, or the one transfer fails: the request is `failed` via `record_failure`
      with a reason the user reads. (Retries come in ticket 04.)
- [x] Cancelling from the core (`is_cancelled`, e.g. the Library track removed) stops the slskd
      transfer and marks the request `cancelled`. Cancel on the Downloader page does the same.
- [x] After a restart, every unfinished request picks up again, starting its current step over.
- [x] Downloader API: a list endpoint with the page's sections (needs you — empty for now —,
      active, queued, finished in the last 7 days), each request with track text, origin, state,
      current attempt (peer, file, quality text), progress and speed; a cancel action.
- [x] Downloader page: Active (track, state, peer, progress bar, speed, Cancel), Queued (Cancel),
      Finished in the last 7 days (outcome, failure reason). Empty sections say so. The page
      polls while anything is active.
- [x] Tests at the seam (HTTP API + job, slskd via `http_wire` with recorded search/transfer
      responses checked against a real slskd, the fake "finishing" a transfer by writing a file):
      Library and Discovery requests arrive in the import folder and their core request is
      `arrived`; nothing found → failed; cancel from the core and from the page; 4 requests →
      3 running, 1 queued; restart resumes. Replace the test-only `downloader` fixtures in the
      Library and Discovery tests where the real handler now serves.
- [x] Vitest for pure logic only (sorting requests into sections). Smoke check clean.
- [x] `docs/manual-test-cases.md`: a Soulseek download end to end (a track from `test_music/`).

## Comments

**2026-12-22 (implementer):** Built. Checked against a real slskd 0.26.2 (inside the VPN
container, logged in to Soulseek with a throwaway account): search, responses, batch enqueue,
transfer states (`Requested`, `Queued, Remotely`, `InProgress`, `Completed, Succeeded`,
`Completed, Rejected`, `Completed, Aborted`), the offline-peer reply, and a full Discovery request
run through Bears' supervisor (a 24-bit FLAC from a peer, progress and speed stored each second,
then moved into the import folder). Recordings and what was seen: `backend/bears/tests/fixtures/http/slskd/README.md`.

Deviation from the spec ("a finished transfer's file is found by the path slskd reports"):
slskd 0.26.2's transfer replies carry no local path. Bears enqueues each attempt with
`POST /api/v0/transfers/downloads/batches` and `options.destination = "bears-<request>-<attempt>"`,
and the finished file is whatever lands in `<downloads folder>/bears-<request>-<attempt>/`
(verified: `bears-1-1/01 - Take On Me.mp3`). The folder is removed once the file has moved.

Other notes:
- An offline peer answers the enqueue with `404` and `"User X appears to be offline"` (not 500).
- Search and enqueue POSTs take turns (an asyncio lock each), and a 429 is waited out 5 times.
- Only audio files qualify (by extension; slskd's `extension` is often empty, so it's read off the
  file name): a peer's `.lrc` has the title's words too.
- Sorting requests into sections happens in the API (`GET /api/downloader/requests` returns them
  sectioned), so the Vitest covers the page's other pure logic: state text, speed text, when to
  keep polling, reading the API's UTC times.
- The Library's tests use the real handler now; Discovery's keep their fake, since they check
  what each job carries and a failed job (the request side).
- `docker-compose.manual.yml` still has no slskd, so the manual case can only run with one added.
- Review fix (2026-12-22): slskd out of reach no longer fails the request with "Couldn't reach
  slskd.". No `BEARS_SLSKD_URL`, or slskd unreachable for a search, means Soulseek has run out
  ("Soulseek isn't set up (see Settings)." / "Couldn't reach Soulseek (see Settings).") and the
  request moves on to the next source (YouTube under the default order). Every search is deleted
  from slskd however it ends, and a cancel stops a running search.
- Review fix (2026-12-22): a file is sent by recording its arrival first, then moving it. A
  request cancelled just as its file was about to be sent no longer leaves that file in the
  import folder as an ordinary Incoming track: it is deleted. Of two endings racing (Let through
  and the request's own confirmed file) only the first sends its file; a stop between the arrival
  and the move is finished after the restart.
