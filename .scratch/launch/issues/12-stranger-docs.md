# 12: Stranger docs

**What to build:** From [What does the README tell a stranger?](../../going-public/issues/12-readme-for-strangers.md),
[Which metadata-API terms block launch?](../../going-public/issues/16-metadata-terms-at-launch.md),
[How do upgrades work for someone running Bears?](../../going-public/issues/14-upgrades-for-users.md) and
[Which license does Bears use?](../../going-public/issues/08-license.md):

- **README**, in order: the pitch ("Bears finds, downloads and tags music for your Navidrome
  library, and never touches a file without asking."), screenshots, the `> [!WARNING]` no-login
  callout, the quick start (one `bears:` service block + a secrets-only `.env`, prerequisites with
  "tested with Navidrome 0.66"), "What Bears will never do to your library" (four lines, each
  checked against the code; a false one is dropped, not softened), Docs links, Responsible use
  (widened to the services an instance calls, linking install.md's section), License, a one-line
  maintainer credit with the GitHub handle, a short `gh attestation verify` note.
- **`docs/install.md`**: sharing folders with Navidrome/slskd, networks, PUID/PGID and ownership,
  every public setting, "Set in the app", "If you've customised Navidrome's config", Upgrading
  (pull, up, read every skipped version's Breaking; back up `/app/state`), reverse proxies and
  `BEARS_ALLOWED_HOSTS`, "Services Bears calls" (each service, use, key, terms link, the Deezer,
  iTunes and Discogs caveats, the Discogs not-affiliated notice, a not-affiliated line), troubleshooting.
- **`CHANGELOG.md`** (Keep a Changelog) with a `0.1.0` "First public release" section.
- A `@pytest.mark.docs` test: the README's compose snippet is a subset of `docker-compose.yml`
  (image, volume targets, port) and its `.env` keys exist in `.env.example`.
- The old named-volumes migration note is dropped.

**Blocked by:** 01, 02, 03, 04, 05, 06, 07, 10, 11

**Status:** ready-for-agent

**Category:** documentation
