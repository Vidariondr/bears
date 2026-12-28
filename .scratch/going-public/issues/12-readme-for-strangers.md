Type: grilling
Blocked by: 10
Status: resolved

# What does the README tell a stranger?

## Question

What does a first-time user from r/selfhosted need in the README and install docs to get Bears
running beside their own Navidrome, and to trust it with their library? Cover:

- prerequisites: their own Navidrome, and optional slskd/VPN;
- folder ownership/PUID;
- the AcoustID key (importer issue 51);
- MusicBrainz contact;
- the "no login: don't expose it" warning ([security posture](10-security-posture.md)): compose publishes on all interfaces, so this carries the weight, including the Docker-bypasses-ufw trap on a VPS;
- screenshots;
- the "what Bears will never do to your library" promise (the PID rule).

Also decide what stays in the README and what moves to `docs/`, and where the decided License
and Responsible-use sections ([Which license does Bears use?](08-license.md)) sit.

## Answer

Grilled 2026-12-28.

**Where things live.** Plain GitHub-rendered markdown, no docs site.
- **README** is for a stranger. In order: the pitch, screenshots, the "no login" warning, the
  quick start, the library promise, a Docs link list (install, SECURITY, CONTRIBUTING,
  architecture), **Responsible use** (the one sentence from [Which license does Bears use?](08-license.md)),
  **License** ("AGPL-3.0-or-later, see LICENSE"), and a one-line maintainer credit with the
  GitHub handle.
- **`docs/install.md`** holds the full setup. It covers sharing folders with Navidrome and slskd
  (and why slskd must use the same path), networks, PUID/PGID and folder ownership, every
  setting, updating (`docker compose pull && docker compose up -d`, pinning `:X.Y.Z`), a
  prose-only section on reverse proxies and `BEARS_ALLOWED_HOSTS`, and troubleshooting.
- **`CONTRIBUTING.md`** gets today's Stack, Running locally, Testing and Project structure,
  merged into the rewrite from [How open is Bears to outside contributions?](04-contribution-policy.md).
- The note about migrating from the old named volumes is dropped, since no public user ever had them.

**Quick start: something to copy, no `curl`.** Users paste Bears into a setup they already have.
- The README shows one `bears:` service block. It uses `image: ghcr.io/<owner>/bears:latest`
  (with a comment: pin `:X.Y.Z` to control updates), `user: "1000:1000"`, the port line with its
  warning comment, the volumes, and an inline `environment:`.
- Non-secret settings are written inline: the Navidrome and slskd URLs, `BEARS_ALLOWED_HOSTS`,
  and the folder paths.
- Secrets come only from `.env`, through compose interpolation (`${NAVIDROME_PASSWORD:?...}`,
  with `:?` on the required ones). Secrets are the Navidrome username and password, the slskd
  API key, the AcoustID key, the Discogs token and `APP_CONTACT`. The working assumption is that
  users keep `.env` encrypted in their own repo.
- The README also shows a minimal secrets-only `.env`.
- **The reference files follow the same split.** `docker-compose.yml` writes plain values inline
  with placeholders, and drops the `PUID`/`DATA_DIR`/`LIBRARY_DIR`/`NAVIDROME_URL`/`SLSKD_URL`
  indirection. It keeps `build: .` beside `image:` for developers. `.env.example` shrinks to
  secrets only. `scripts/dev` still reads secrets from `.env`.
- **A `@pytest.mark.docs` test keeps the snippet honest.** The README's compose snippet must be a
  subset of `docker-compose.yml` (same image, volume targets and port), and every key in its
  `.env` must exist in `.env.example`.

**The "no login" warning.** A `> [!WARNING]` callout directly above the quick start says three
things: no login, so anyone who reaches the port controls the library and downloads; keep Bears on
a trusted LAN or behind a reverse proxy that does auth; on a VPS, Docker's ports bypass
ufw/firewalld, so use `"127.0.0.1:8000:8000"`. It links to SECURITY.md and to install.md's
reverse-proxy section. Together with the compose comment from
[What security posture does Bears launch with?](10-security-posture.md), these are the two places
that carry the warning.

**Prerequisites.**
- **Required:** Docker with Compose v2, and your own Navidrome, with a "tested with Navidrome
  0.66" line.
- **Optional:** your own slskd. Without it, downloads come from YouTube through the bundled
  yt-dlp.
- No VPN advice beyond the existing neutral networking line in install.md.
- **0.66 has to be tested before launch.** A launch-blocking build issue, **Re-verify Bears
  against Navidrome 0.66**, covers three things: re-read 0.66's changelog and PID config against
  `docs/navidrome-pid.md` (updating its dated facts), move the manual env to 0.66 and run
  `/manual-test`, and fix what breaks. The README names 0.66 only once that passes. The release
  checklist gets a step: "bump the tested Navidrome version when re-verified". No CI job tests
  against Navidrome.

**AcoustID.** The importer's issue 51 (from 2027-01-01, lookups need a user key, and Bears ships
its own app key) is **launch-blocking**. The docs describe how things work after the fix: "your
free AcoustID user key from acoustid.org", optional but strongly recommended.

**MusicBrainz contact.** The default User-Agent becomes
`Bears/<real version> ( https://github.com/<owner>/bears )`. `APP_CONTACT` becomes optional
("add your email if you're a heavy user"), and the quick start never asks for it.

**The library promise.** A short "What Bears will never do to your library" section with four
lines, each checked against the code by the build issue. A line that turns out false is dropped,
not softened:
- It never changes tags or moves a library file without you accepting it.
- Before any change that would give a track a new Navidrome ID (which loses its favorites,
  ratings, play counts and playlist entries), it warns you first.
- It never writes to Navidrome's database. It only asks Navidrome to rescan.
- It doesn't delete library files outright. Removing one sets it aside where you can get it
  back, and a Trim can be undone.

It links to `docs/navidrome-pid.md`.

**Screenshots.** Three images: Incoming album review, Library and Discovery. A script seeds a fake
library (made-up artists, generated plain covers) and takes them with `scripts/screenshot`, so
they can be redone whenever the UI changes. They're stored in `docs/images/`, with light and dark
versions of the hero image only. The maintainer's real library is never used.
