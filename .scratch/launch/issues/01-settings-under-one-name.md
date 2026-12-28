# 01: Settings under one name

**What to build:** Every setting is read only under its `BEARS_*` name, and Bears checks its
environment at start. Today `backend/bears/config.py` reads six credentials under both names
through `also_unprefixed` (`NAVIDROME_USERNAME`, `NAVIDROME_PASSWORD`, `ACOUSTID_API_KEY`,
`APP_CONTACT`, `DISCOGS_TOKEN`, `SLSKD_API_KEY`), and compose defaults the password to `changeme`
(`docker-compose.yml:30`, `.env.example:30`).

- Delete `also_unprefixed`. `BEARS_NAVIDROME_URL`, `BEARS_NAVIDROME_USERNAME` and
  `BEARS_NAVIDROME_PASSWORD` are required: no `admin`/`changeme`/`http://navidrome:4533` defaults;
  Bears refuses to start naming the missing ones.
- At start: an unknown `BEARS_*` variable logs a warning naming it plus the closest real setting
  when one is near; a name on the **removed-names list** (in code, append-only) refuses start naming
  its replacement — seeded with the old unprefixed names, `ACOUSTID_API_KEY`/`BEARS_ACOUSTID_API_KEY`
  (importer 51's rename) and `BEARS_MODULE_*_ENABLED` (slice 02); an invalid value refuses start as
  today. `BEARS_DEV_*` is skipped by the check.
- Dev scripts' variables (`BEARS_URL`, `BEARS_API_URL`, `BEARS_MANUAL_*`, ...) move under `BEARS_DEV_*`.
- Reference files split: `docker-compose.yml` writes plain values inline with placeholders, drops
  the `PUID`/`DATA_DIR`/`LIBRARY_DIR`/`NAVIDROME_URL`/`SLSKD_URL` indirection, keeps `build: .` beside
  `image: ghcr.io/<owner>/bears:latest`, takes secrets via `${BEARS_…:?…}` (`:?` on the required
  ones); `.env.example` shrinks to secrets only (Navidrome username/password, slskd API key,
  AcoustID user key, Discogs token, `BEARS_APP_CONTACT`); `scripts/dev` still reads secrets from `.env`.
- The compose port line stays `"8000:8000"` with a comment warning it listens on every interface
  and giving `"127.0.0.1:8000:8000"` as the alternative.

**Decided in:** [Which settings are Bears's public configuration?](../../going-public/issues/13-configuration-surface.md),
[What does the README tell a stranger?](../../going-public/issues/12-readme-for-strangers.md),
[What security posture does Bears launch with?](../../going-public/issues/10-security-posture.md).

**Acceptance:** tests for each start check (missing required, unknown with a near-miss suggestion,
removed name, `BEARS_DEV_*` ignored); no reference to an unprefixed name left in code, compose,
`.env.example` or `scripts/`.

**Blocked by:** importer-backlog 51

**Status:** resolved (implemented 2026-12-28; manual check pending)

**Category:** enhancement
