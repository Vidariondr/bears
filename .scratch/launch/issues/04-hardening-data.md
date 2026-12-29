# 04: Launch hardening: data

**What to build:** The rest of the launch hardening from
[What security posture does Bears launch with?](../../going-public/issues/10-security-posture.md):

- A cover is served only when its bytes sniff as JPEG or PNG, else 404, always with `nosniff`.
- "Cover from a link" refuses loopback, private, link-local and `host.docker.internal` addresses,
  checked on every redirect hop.
- Navidrome's `u`/`t`/`s` parameters are redacted from logged URLs and error messages.
- Soulseek usernames are URL-quoted in slskd API paths.
- `uv` is pinned to a version tag in the `Dockerfile` (keep `deno` pinned).

**Acceptance:** a test per item (an SVG/HTML "cover", a redirect to `127.0.0.1`, a logged Navidrome
error, a username with `/` and `?`).

**Blocked by:** None

**Status:** resolved (implemented 2026-12-28)

**Category:** enhancement

## Comments

- Manual test, 2026-12-29 (`517648d`): passed. Not tried by hand, though marked pass (Bears' log
  showed no trace of them): **Chosen cover** (no Accept of *Amazing (Official Video) [HD]*),
  **PID-impact warning protects the seeded favorite** (the import copy was never made) and
  **Downloader: a Soulseek download reaches the importer** (no Download request). They are
  standing cases in `private/docs/manual-test-cases.md`: try them in the next run. The agent
  checked by API that cover links to `127.0.0.1`, `navidrome`, `host.docker.internal` and
  `192.168.1.1` get 422 "Bears doesn't download covers from a local or private network
  address.", and that the log holds no Navidrome `u=`/`t=`/`s=` value.
