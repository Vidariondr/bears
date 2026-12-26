Type: research
Status: resolved

# What can someone do to a Bears instance?

## Question

Bears has no login. Map its attack surface as shipped by `docker-compose.yml`: what an
unauthenticated client on the network can do via the API (delete/move/retag library files, trigger
downloads, path traversal through file or folder parameters, SSRF through URLs passed to
yt-dlp or HTTP clients, argument injection into yt-dlp/ffmpeg/fpcalc, uploads), what the
container can reach (mounted folders, the slskd API key, Navidrome credentials in `.env`), and
what an XSS from tag text or remote metadata could do. Also, which GitHub
security features apply (private vulnerability reporting, secret scanning + push protection,
CodeQL, Dependabot alerts) and what a SECURITY.md for a no-login self-hosted app usually says
(e.g. "put it behind a reverse proxy with auth"). Rank findings by severity with file:line.

## Answer

Findings: `docs/research/attack-surface.md` on branch `research/attack-surface` (commit `0c1f294`,
never merged). The evidence is code reading plus the app's OpenAPI schema; nothing was run against a
live instance.

- **High: no auth, and it listens on every interface** (`docker-compose.yml:14` `"8000:8000"`,
  `docker-entrypoint.sh:14` `0.0.0.0`; published ports bypass ufw). Anyone who reaches the port can:
  - read and stream the library;
  - retag, move or Trim tracks, and delete Leftover folders (undo lasts only 7 days);
  - upload files and Accept them into Navidrome's folder;
  - start Soulseek or YouTube downloads through the user's account and VPN;
  - replace the YouTube cookies file.

  Secrets are never in an API response.
- **Medium:**
  - DNS rebinding: there's no Host check, so any web page the user visits can drive the API.
  - Stored XSS: a cover is served with the type its tag claims (`core/covers.py:118-123`). A
    Soulseek file with a `text/html` picture would pass Verification.
  - CSRF on bodiless POSTs with guessable ids: Undo, Gather, Find missing, Redownload,
    discard/let through an Unverified download.
- **Medium-low: SSRF through "cover from a link".** Any URL is fetched with redirects followed,
  host and metadata addresses included.
- **Low:**
  - The Navidrome token and salt reach `docker logs` through httpx errors, which users will paste
    into public issues.
  - Soulseek usernames go into slskd API paths unescaped.
  - Uploads have no size cap.
- **Info:** no CSP, `nosniff` or frame headers; `NAVIDROME_PASSWORD` defaults to `changeme`;
  `uv:latest` is unpinned.
- **Held up:** no path traversal, no argument injection, no yt-dlp SSRF, no XSS in the React UI.
- **GitHub features:**
  - Private vulnerability reporting: off by default, so turn it on.
  - Secret scanning: automatic.
  - Push protection: on for personal pushes, but enable it per repository.
  - CodeQL default setup: needs switching on.
  - Dependabot: the dependency graph doesn't read `uv.lock`, but updates do support uv.
- **SECURITY.md comparables:** Navidrome, Sonarr v4, MeTube (no login: "put a reverse proxy with
  auth in front"), beets web. An outline for Bears is in the doc.
