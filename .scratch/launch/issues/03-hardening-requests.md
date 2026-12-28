# 03: Launch hardening: requests

**What to build:** Closes the findings of [What can someone do to a Bears instance?](../../going-public/issues/09-attack-surface.md)
that reach Bears from a browser.

- **DNS rebinding:** a Host-header allowlist: any IP literal, `localhost`, and the names in
  `BEARS_ALLOWED_HOSTS` (comma-separated exact hostnames, compared ignoring case and port, empty
  default, no wildcard, no allow-all). Anything else gets 400.
- **CSRF:** a middleware refuses every non-GET whose `Origin` (falling back to `Sec-Fetch-Site`)
  isn't same-origin, bodiless POSTs included.
- **Headers** on every response: `X-Content-Type-Options: nosniff`,
  `Content-Security-Policy: frame-ancestors 'none'`, `X-Frame-Options: DENY`,
  `Referrer-Policy: same-origin`.

**Decided in:** [What security posture does Bears launch with?](../../going-public/issues/10-security-posture.md),
[Which settings are Bears's public configuration?](../../going-public/issues/13-configuration-surface.md).

**Acceptance:** tests for a rebinding Host, an allowed proxy name, a cross-site POST with and
without `Origin`, and the headers; `scripts/dev` (Vite proxy on another port) and the smoke check
still work.

**Blocked by:** 01

**Status:** resolved (implemented 2026-12-28; manual check pending)

**Category:** enhancement
