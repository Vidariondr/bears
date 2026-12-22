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

**Status:** ready-for-agent

- [ ] The downloader registers the `download.request` handler; the handler only stores a
      downloader request row (search text, origin, state `queued`) and returns. With the handler
      registered, the Library's Redownload / Find download and Discovery's Download bar appear
      (`downloads_available`).
- [ ] A downloader supervisor, started and stopped with the app, runs up to 3 requests at once
      (a constant here; ticket 04 makes it a setting). Its states follow the spec's state list.
- [ ] Soulseek step: search `artist title`; take the first file whose name (without folder and
      extension) contains every word of the title (ignoring case and accents) and whose length,
      when reported, is within ±10 s of the request's duration. Enqueue the transfer, poll its
      progress (stored, shown on the page), and on completion find the file by the path slskd
      reports.
- [ ] The finished file moves atomically into the import folder, keeping its name (a taken name
      gets a suffix), and the downloader calls `record_arrival`. The request is `sent`.
- [ ] Nothing qualifies, or the one transfer fails: the request is `failed` via `record_failure`
      with a reason the user reads. (Retries come in ticket 04.)
- [ ] Cancelling from the core (`is_cancelled`, e.g. the Library track removed) stops the slskd
      transfer and marks the request `cancelled`. Cancel on the Downloader page does the same.
- [ ] After a restart, every unfinished request picks up again, starting its current step over.
- [ ] Downloader API: a list endpoint with the page's sections (needs you — empty for now —,
      active, queued, finished in the last 7 days), each request with track text, origin, state,
      current attempt (peer, file, quality text), progress and speed; a cancel action.
- [ ] Downloader page: Active (track, state, peer, progress bar, speed, Cancel), Queued (Cancel),
      Finished in the last 7 days (outcome, failure reason). Empty sections say so. The page
      polls while anything is active.
- [ ] Tests at the seam (HTTP API + job, slskd via `http_wire` with recorded search/transfer
      responses checked against a real slskd, the fake "finishing" a transfer by writing a file):
      Library and Discovery requests arrive in the import folder and their core request is
      `arrived`; nothing found → failed; cancel from the core and from the page; 4 requests →
      3 running, 1 queued; restart resumes. Replace the test-only `downloader` fixtures in the
      Library and Discovery tests where the real handler now serves.
- [ ] Vitest for pure logic only (sorting requests into sections). Smoke check clean.
- [ ] `docs/manual-test-cases.md`: a Soulseek download end to end (a track from `test_music/`).
