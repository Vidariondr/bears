# 01: slskd connection and the downloads folder

**What to build:** Bears can reach slskd and has a private downloads folder the importer doesn't
watch. The Settings page gets a Downloader section showing whether slskd is reachable and logged
in to Soulseek. Nothing is downloaded yet. Spec: `.scratch/downloader/spec.md` ("Deployment",
"Soulseek search and choice" first bullet, "Settings").

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] New setting `BEARS_DOWNLOADS_DIR` (default `/data/downloads`); the app creates nothing
      outside it and fails clearly at start if it can't write it, the way it treats the import
      folder.
- [ ] `docker-compose.yml`: the same host folder (`${DATA_DIR}/downloads`) is mounted into Bears
      and as slskd's downloads folder; the import folder is no longer mounted into slskd. Bears
      gets `BEARS_SLSKD_URL` / `BEARS_SLSKD_API_KEY`; slskd is configured with the same key.
      Check how the slskd image takes an API key and its downloads folder from the environment
      (`docker image inspect`, its docs, one request against a running container) and quote the
      evidence here under `## Comments`.
- [ ] README's production section lists the downloads folder among the folders to create.
- [ ] A slskd client goes through `bears.core.http` (its own per-service entry: base URL, API key
      header, timeout). This ticket needs only "is it reachable, and is it logged in to
      Soulseek"; record the real response(s) under `tests/fixtures/http/slskd/` with a README
      saying which request and when.
- [ ] Downloader API: a status endpoint returning slskd reachable / logged in, and whether an
      AcoustID key is set (used by later tickets' warning).
- [ ] Settings page: a Downloader section showing the slskd status in plain words ("Connected to
      Soulseek", "slskd isn't reachable at …", "slskd is running but not logged in to Soulseek").
- [ ] Tests through `http_wire`: reachable and logged in, reachable but logged out, unreachable,
      no URL configured. The smoke check stays clean with slskd unreachable.
- [ ] `scripts/manual-env check` passes after the compose changes.
