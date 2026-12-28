Type: grilling
Blocked by: 09
Status: resolved

# What security posture does Bears launch with?

## Question

Given the attack-surface findings (issue 09), Bears has no login and listens on every interface,
and outsiders can reach it through DNS rebinding, CSRF and a cover-type XSS.
- Does Bears gain its own auth (a single password / token, or trusting a reverse proxy's auth
  header), or stay no-login behind a reverse proxy, as MeTube does?
- What does `docker-compose.yml` publish by default (`127.0.0.1:8000` vs all interfaces)?
- Which findings must be fixed before the first public release, and which are acceptable for now?
  The candidates: the Host-header check, CSRF on bodiless POSTs, serving covers as JPEG/PNG only
  with `nosniff`, the SSRF guard, the Navidrome token in logs, escaping slskd usernames, the
  upload cap, security headers, and the `changeme` default.
- What does SECURITY.md promise: threat model, supported versions, how to report, scope?
- Which GitHub security features get switched on?

## Answer

- **No login at launch**, as MeTube does: anyone who can reach Bears is trusted with everything
  it can do. The docs say to keep it on a trusted network or behind a reverse proxy that does
  auth. Built-in auth (a password or token) and trusting a proxy's `Remote-User` header were
  both rejected for launch. Built-in auth is a later effort, outside this map.
- **Compose publishes `"8000:8000"` (all interfaces)**, so a LAN install works at once.
  Loopback-only was rejected. The trade-off: on a VPS, Docker's published port bypasses ufw, so
  the warning has to sit in two places. One is a comment on the compose line, with
  `"127.0.0.1:8000:8000"` given as the alternative. The other is the README's "no login: don't
  expose it" section ([What does the README tell a stranger?](12-readme-for-strangers.md)).
- **Fixed before the first public release** (one "Launch hardening" build issue, or a few if
  they slice naturally). Findings are from [What can someone do to a Bears instance?](09-attack-surface.md).
  - DNS rebinding: a Host-header allowlist. Any IP literal, `localhost`, and the names in a new
    `BEARS_ALLOWED_HOSTS` are allowed. Rebinding needs a domain name, so the default closes it
    with no config. Reverse-proxy users add their own name.
  - CSRF: a middleware refuses every non-GET whose `Origin` (falling back to `Sec-Fetch-Site`)
    isn't same-origin. This covers the bodiless POSTs, and the JSON routes stop relying on
    FastAPI's content-type check.
  - Cover XSS: a cover is served only if its bytes sniff as JPEG or PNG, otherwise 404, and
    always with `nosniff`.
  - SSRF in "cover from a link": loopback, private, link-local and `host.docker.internal`
    addresses are refused, checked on every redirect hop.
  - The Navidrome `u`/`t`/`s` parameters are redacted from logged URLs and errors.
  - Soulseek usernames are URL-quoted in slskd API paths.
  - Minimal security headers: `nosniff`, `frame-ancestors 'none'` + `X-Frame-Options: DENY`,
    `Referrer-Policy: same-origin`.
  - `NAVIDROME_PASSWORD` is required in compose (`:?`); the `changeme` default goes.
  - `uv` is pinned in the `Dockerfile`, and Dependabot bumps it.
- **Deferred to the backlog:** a full CSP, and an upload size cap (anyone who can upload can
  already delete things).
- **GitHub security features, all on:**
  - private vulnerability reporting;
  - secret scanning with push protection (set per repository);
  - CodeQL default setup (Python, JS/TS, Actions);
  - Dependabot alerts and security updates.

  Add the dependency-submission action so `uv.lock` reaches the dependency graph, but only if
  it's cheap. Otherwise accept thin Python alerts.
- **SECURITY.md:**
  - **Threat model:** whoever can reach Bears is trusted with all of it, by design.
  - **In scope:**
    - acting through Bears without reaching the port: DNS rebinding, CSRF, XSS from tags,
      covers or remote metadata, SSRF;
    - secrets (Navidrome, slskd, AcoustID, Discogs, YouTube cookies) leaking into responses or
      logs;
    - reads or writes outside the mounted folders;
    - a crafted downloaded or uploaded file getting code execution.
  - **Out of scope:**
    - "there's no login";
    - anything that needs access to the port, DoS included;
    - Navidrome's, slskd's or yt-dlp's own bugs, which go upstream.
  - **Supported versions:** the latest release only, while Bears is pre-1.0.
  - **Reporting:** GitHub private vulnerability reporting only, with no email address. No
    response-time promise, matching [How open is Bears to outside contributions?](04-contribution-policy.md).
    A fix ships in a release, then a GHSA is published crediting the reporter unless they
    decline.
- **No ADR** for "no login". Adding auth later isn't hard to reverse, and SECURITY.md's threat
  model records why.
