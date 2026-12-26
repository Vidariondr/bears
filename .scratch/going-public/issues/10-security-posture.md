Type: grilling
Blocked by: 09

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
