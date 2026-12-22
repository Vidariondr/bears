# slskd REST API, recorded 2026-12-22 (slskd 0.26.2.0, `slskd/slskd:latest`)

From a throwaway slskd container with an API key and no Soulseek account (so it never logs in),
through Bears' own client with `BEARS_SLSKD_URL` pointing at it.

| File | Request (`bears.modules.downloader.slskd`) |
|---|---|
| `server_logged_out.json` | `get_server_state()`: `GET /api/v0/server` with `X-API-Key` |

Not recorded (no Soulseek account to log in with): per slskd 0.26.2's `ServerState` source, a
logged-in slskd sets `isConnected` and `isLoggedIn`, `state` holds flags like
`"Connected, LoggedIn"`, and `address`, `ipEndPoint` and `username` (left out above while
disconnected) appear. Seen for real: a missing or wrong key gets `401` with an empty body.
