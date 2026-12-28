Type: grilling
Status: resolved

# Which settings are Bears's public configuration?

## Question

Which settings does a stranger get as public API that must stay stable across releases, and
what happens to the rest? Cover:

- every setting in `backend/bears/config.py`, sorted into public (documented in
  `docs/install.md`, stable), dev-only (e.g. `BEARS_MODULE_<NAME>_ENABLED`: hidden, documented
  for contributors, or removed), and manual-env-only (moves to the private repo, per
  [What does the public repo contain?](03-what-ships.md));
- the naming: today Bears reads `BEARS_<SETTING>` and also a few unprefixed names
  (`NAVIDROME_USERNAME`, `ACOUSTID_API_KEY`, ...) from `.env`. With
  [What does the README tell a stranger?](12-readme-for-strangers.md) putting non-secrets
  inline as `BEARS_*` and secrets in `.env` through compose interpolation, does the unprefixed
  fallback stay, and which secrets are required vs optional;
- `BEARS_ALLOWED_HOSTS` ([What security posture does Bears launch with?](10-security-posture.md)):
  public from day one, its format and default;
- the AcoustID rename from importer issue 51 (`ACOUSTID_API_KEY` becoming the *user* key);
- settings stored in the database through the UI (e.g. the downloader's user settings) vs
  environment: which one wins, and whether they count as public configuration;
- how an unknown or removed setting is reported at start (ignored, warned, refused).

## Answer

Grilled 2026-12-28.

**"Public" means a promise to the people running Bears.** A public setting is documented in
`docs/install.md` and stable from release to release. Renaming it, removing it, or changing its
meaning or format is a breaking change and follows the upgrade policy in
[How do upgrades work for someone running Bears?](14-upgrades-for-users.md). Dev-only settings
still work, but they are documented for contributors only and can change in any release.

**The public settings.**
- **Required:** `BEARS_NAVIDROME_URL`, `BEARS_NAVIDROME_USERNAME`, `BEARS_NAVIDROME_PASSWORD`.
  The `admin` and `changeme` defaults go. Bears refuses to start without all three, and compose
  uses `:?` on them. Navidrome 0.65's API keys were considered and rejected: Bears keeps the
  username and password.
- **Optional:**
  - `BEARS_SLSKD_URL`, `BEARS_SLSKD_API_KEY`: without them, there is no Soulseek.
  - `BEARS_ACOUSTID_USER_KEY`: the rename from importer issue 51, with no alias for
    `ACOUSTID_API_KEY` because no public user ever had it. Without it, there is no
    fingerprinting. It is strongly recommended.
  - `BEARS_DISCOGS_TOKEN`
  - `BEARS_APP_CONTACT`: overrides the default User-Agent contact, which is the repo URL
    ([What does the README tell a stranger?](12-readme-for-strangers.md)).
  - `BEARS_ALLOWED_HOSTS`: a comma-separated list of exact hostnames, compared ignoring case and
    port, with an empty default. IP literals and `localhost` are always allowed
    ([What security posture does Bears launch with?](10-security-posture.md)). There is no
    wildcard and no allow-all; each subdomain is listed separately.
  - `BEARS_PID_TRACK_EXPR`, `BEARS_PID_ALBUM_EXPR`, `BEARS_NAVIDROME_ARTIST_SPLIT`:
    documented under "If you've customised Navidrome's config".
  - `BEARS_LIBRARY_SCAN_INTERVAL`, `BEARS_DISCOVERY_CHECK_INTERVAL`
  - `BEARS_DISABLED_MODULES`: see below.
- **The container mount targets are public** (`/data/import`, `/data/library`,
  `/data/downloads`, `/app/state`), because users write them into their compose file.

**Dev-only:** `BEARS_IMPORT_DIR`, `BEARS_LIBRARY_DIR`, `BEARS_DOWNLOADS_DIR`, `BEARS_DB_PATH`
(for `scripts/dev`). These are documented in `CONTRIBUTING.md` and carry no stability promise.
None of the settings are manual-env-only.

**Disabling modules.** `BEARS_DISABLED_MODULES` replaces the five
`BEARS_MODULE_<NAME>_ENABLED` flags.
- It is a comma-separated list with an empty default. The names `discovery`, `downloader`,
  `importer`, `library` and `audio_editor` become public: renaming a module later keeps its old
  name working here.
- A disabled module loses its page and navigation entry, its routes return 404, and its
  background jobs and timers don't run. Its stored data is left untouched, so re-enabling it
  resumes where it was.
- Knock-on effects: with `downloader` disabled, the Download buttons in Library and Discovery
  disappear. With `importer` disabled, downloads sit in the import folder and the Downloads
  page says so.
- Any combination is allowed, including all five.

**One name per setting.** Every setting is read only under its `BEARS_*` name, in `.env`, in
compose interpolation (`BEARS_NAVIDROME_PASSWORD: ${BEARS_NAVIDROME_PASSWORD:?…}`) and in
`scripts/dev`. The unprefixed fallback (`also_unprefixed`) is deleted.

**Checks at start:**
- An unknown `BEARS_*` variable: Bears starts and logs a warning naming it, plus the closest real
  setting when one is near (a typo).
- A removed or renamed name stops Bears from starting with a message naming the replacement.
  The list is in code and starts with `ACOUSTID_API_KEY`, the old unprefixed names and
  `BEARS_MODULE_*_ENABLED`. Whether a future rename gets a deprecation period instead is for
  the upgrades ticket.
- An invalid value stops Bears from starting, as it does today.
- The dev scripts' variables (`BEARS_URL`, `BEARS_API_URL`, `BEARS_MANUAL_*`, ...) move under
  `BEARS_DEV_*`, which the check skips.

**Environment vs settings in the app.** Each setting lives in exactly one place.
- The **environment** holds how the deployment reaches things, the secrets, and the mirrors of
  Navidrome's config. This is the public configuration.
- **Settings in the app** (the `settings` table: library layout, Windows-compatible names, cover
  art mode, ReplayGain, ListenBrainz username, the downloader's limits, quality and source
  order) are the user's own data. Upgrades preserve them, but their keys are internal, and no
  environment variable sets or overrides them.
- `docs/install.md` gets a short "Set in the app" list saying exactly that.

**After launch:** a settings pass (more settings, and whether any become editable in the UI with
a precedence rule) is a `needs-triage` backlog issue filed at cutover. It is out of this map's
scope.
