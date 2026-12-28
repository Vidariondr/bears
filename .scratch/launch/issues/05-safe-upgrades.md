# 05: Safe upgrades

**What to build:** What [How do upgrades work for someone running Bears?](../../going-public/issues/14-upgrades-for-users.md)
decided, plus the real version:

- The version comes from package metadata everywhere: the app and the User-Agent (today hardcoded
  `Bears/0.1`, `backend/bears/core/http.py:299`). Default User-Agent:
  `Bears/<version> ( https://github.com/<owner>/bears )`; `BEARS_APP_CONTACT` overrides the contact.
  The owner/repo is one constant.
- At start Bears logs its version, and "migrated database from X to Y" when it migrated.
- Before migrating: an unknown (newer) DB revision refuses start with "This database was written by
  a newer Bears (rev X). Run that version again, or restore the backup taken before the upgrade."
- When migrations are pending: an online SQLite backup to
  `/app/state/backups/bears-<old version>-<timestamp>.db`, newest 3 kept, path logged; a failed copy
  refuses to migrate.
- An upgrade test that migrates to head from every DB snapshot under a fixtures folder (empty until
  `v0.1.0`), plus a test that fails when the latest `v*` tag has no snapshot (passes with no tags).

**Acceptance:** tests for the refusal, backup rotation, a failed backup, and the snapshot harness
with a synthetic snapshot.

**Blocked by:** 01

**Status:** resolved (implemented 2026-12-28; manual check pending)

**Category:** enhancement
