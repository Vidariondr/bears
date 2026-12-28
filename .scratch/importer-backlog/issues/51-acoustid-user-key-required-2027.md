# 51: AcoustID lookups need a user key from 2027-01-01

**What to build:** AcoustID's terms change on 2027-01-01. A lookup must then carry a *user* key, and
the *application* key (`client`) is the one the developer registers once and ships with the app.
Without a user key the lookup is refused with error code 21. Bears sends the one configured key as
`client` (`backend/bears/core/metadata_apis/acoustid.py:16`, `"client": settings.acoustid_api_key`)
and no `user`, so Incoming-track fingerprint matching and downloader Verification
(`modules/downloader/verification.py:54`) will stop working on that date.

Evidence: the AcoustID terms and web-service docs, quoted in `docs/research/dependency-licenses.md`
on branch `research/dependency-licenses` (lines ~205-220, fetched 2026-12-26). Re-check the page
while triaging: it is the only source for this.

Open for triage:
- Register a Bears application key (acoustid.org/new-application) and ship it in the code (public
  once the repo is public, as AcoustID intends), and rename the setting to the user key.
- Does an existing `ACOUSTID_API_KEY` user setting become the `user` param as it is? Migration note
  for `.env.example` and the README.
- Free for non-commercial use only; 3 requests/s per user.

**Blocked by:** None. Surfaced by the Going public map's license research
(`.scratch/going-public/issues/07-dependency-licenses.md`).

**Status:** needs-triage

**Category:** bug

## Comments

- From the Going public map's README decision (`.scratch/going-public/issues/12-readme-for-strangers.md`):
  this issue **blocks the public launch**. The README and `docs/install.md` describe the state after
  this fix: the user puts their own free AcoustID *user* key in `.env` (optional but strongly
  recommended), and Bears ships its application key.
- From the Going public map's configuration decision (`.scratch/going-public/issues/13-configuration-surface.md`):
  the user key is read only as `BEARS_ACOUSTID_USER_KEY`, with no alias. `ACOUSTID_API_KEY`
  (prefixed or not) goes on the removed-names list, which refuses to start and names the new
  setting.
- From the Going public map's cutover decision (`.scratch/going-public/issues/18-cutover-checklist.md`):
  triage and fix this **now**, as an ordinary importer issue, ahead of the launch work (due
  2027-01-01). Launch slice 01 (`.scratch/launch/issues/01-settings-under-one-name.md`) waits on it
  and adds the old names to the removed-names list.
