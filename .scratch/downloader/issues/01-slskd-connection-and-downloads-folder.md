# 01: slskd connection and the downloads folder

**What to build:** Bears can reach slskd and has a private downloads folder the importer doesn't
watch. The Settings page gets a Downloader section showing whether slskd is reachable and logged
in to Soulseek. Nothing is downloaded yet. Spec: `.scratch/downloader/spec.md` ("Deployment",
"Soulseek search and choice" first bullet, "Settings").

**Blocked by:** None (can start immediately)

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] New setting `BEARS_DOWNLOADS_DIR` (default `/data/downloads`); the app creates nothing
      outside it and fails clearly at start if it can't write it, the way it treats the import
      folder.
- [x] `docker-compose.yml`: the same host folder (`${DATA_DIR}/downloads`) is mounted into Bears
      and as slskd's downloads folder; the import folder is no longer mounted into slskd. Bears
      gets `BEARS_SLSKD_URL` / `BEARS_SLSKD_API_KEY`; slskd is configured with the same key.
      Check how the slskd image takes an API key and its downloads folder from the environment
      (`docker image inspect`, its docs, one request against a running container) and quote the
      evidence here under `## Comments`.
- [x] README's production section lists the downloads folder among the folders to create.
- [x] A slskd client goes through `bears.core.http` (its own per-service entry: base URL, API key
      header, timeout). This ticket needs only "is it reachable, and is it logged in to
      Soulseek"; record the real response(s) under `tests/fixtures/http/slskd/` with a README
      saying which request and when.
- [x] Downloader API: a status endpoint returning slskd reachable / logged in, and whether an
      AcoustID key is set (used by later tickets' warning).
- [x] Settings page: a Downloader section showing the slskd status in plain words ("Connected to
      Soulseek", "slskd isn't reachable at …", "slskd is running but not logged in to Soulseek").
- [x] Tests through `http_wire`: reachable and logged in, reachable but logged out, unreachable,
      no URL configured. The smoke check stays clean with slskd unreachable.
- [x] `scripts/manual-env check` passes after the compose changes.

## Comments

**slskd evidence (2026-12-22, `slskd/slskd:latest` = 0.26.2.0).** `docker image inspect`:

```
SLSKD_HTTP_PORT=5030  SLSKD_APP_DIR=/app  SLSKD_DOCKER_VERSION=0.26.2.0+e472ecd7
Entrypoint ["/usr/bin/tini","--","/entrypoint.sh"]  Cmd ["./slskd"]  User ""
```

The API key comes from `SLSKD_API_KEY` (source `Options.cs`: `[EnvironmentVariable("API_KEY")]`
under the `SLSKD_` prefix; docs/config.md: send it as `X-API-Key`), the downloads folder from
`SLSKD_DOWNLOADS_DIR`. One run with `-e SLSKD_API_KEY=bears-recording-key-0123456789
-e SLSKD_DOWNLOADS_DIR=/data/downloads -v …/downloads:/data/downloads` (no Soulseek account):

```
$ curl -i localhost:15030/api/v0/server                       # no key
HTTP/1.1 401 Unauthorized   Content-Length: 0   WWW-Authenticate: Bearer
$ curl -i -H 'X-API-Key: wrong-key-0123456789abc' …/api/v0/server
HTTP/1.1 401 Unauthorized   Content-Length: 0
$ curl -i -H 'X-API-Key: bears-recording-key-0123456789' …/api/v0/server
HTTP/1.1 200 OK
{"state":"None","isConnected":false,"isConnecting":false,"isLoggedIn":false,"isLoggingIn":false,"isTransitioning":false}
$ curl -H 'X-API-Key: …' …/api/v0/options   → "directories": {"incomplete": "/app/incomplete", "downloads": "/data/downloads"}
```

slskd's log said `Not connecting to the Soulseek server; username and/or password invalid` (empty
credentials) and kept serving the API. It still creates an empty `/app/downloads` inside its own
`/app` folder; harmless.

**Decisions.**
- Compose mounts `${DATA_DIR}/downloads` at `/data/downloads` in both containers and sets
  `SLSKD_DOWNLOADS_DIR=/data/downloads`, so a path means the same in both and the mount no longer
  nests inside slskd's `/app` (README's mkdir drops `slskd/downloads`, adds `downloads`).
- The key is a new required `.env` var `SLSKD_API_KEY` (16 to 255 characters): Compose refuses to
  start without it (`${SLSKD_API_KEY:?…}`) rather than shipping a default key on a published
  port. Bears also reads it unprefixed for a local run, like `ACOUSTID_API_KEY`.
  `scripts/manual-env check` sets a throwaway one.
- `bears.core.http` grew two `_ServiceConfig` fields, `base_url_setting` and `api_key_header`;
  the `slskd` entry uses them (timeout 5 s).
- The status endpoint is `GET /api/downloader/connection` (`slskd`, `message`, `verification`);
  `/status` stays for the placeholder page. A fourth case beyond the ticket's three: a 401 reads
  "slskd at … turned down Bears' API key: BEARS_SLSKD_API_KEY has to match slskd's
  SLSKD_API_KEY.", since a mismatched key is the likeliest first-start mistake and isn't
  "unreachable".
- No logged-in recording: the main checkout's `.env` has empty `SOULSEEK_USERNAME`/`PASSWORD`.
  The logged-in test sets the flags on the recorded logged-out reply (README says so).
- Review fix (2026-12-22): the status messages no longer name slskd or its settings (CODING_STANDARDS
  "User-facing copy"): "Can't reach the Soulseek client.", "Soulseek isn't set up, so downloads
  don't use it.", "The Soulseek client turned Bears away: their keys don't match.", "The Soulseek
  client is running but isn't logged in to Soulseek.". The address and the settings to fix are in
  the connection endpoint's new `detail`, shown as the status's tooltip. With the downloader turned
  off, the start-up check no longer requires the downloads folder.
