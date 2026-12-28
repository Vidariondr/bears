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

**Status:** resolved (implemented 2026-12-28; manual check pending)

**Category:** enhancement
