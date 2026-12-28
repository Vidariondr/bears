Type: grilling
Blocked by: 13
Status: resolved

# How do upgrades work for someone running Bears?

## Question

Migrations run on start, and users update by hand (`docker compose pull && docker compose up -d`,
or a pinned `:X.Y.Z`, per [What do CI and releases look like?](06-ci-release-pipeline.md)).
What does Bears promise about upgrading? Cover:

- the version policy before 1.0: what a minor vs patch bump means, and what counts as
  breaking (the DB schema, the public settings decided in
  [Which settings are Bears's public configuration?](13-configuration-surface.md), the
  folder layout, the compose snippet);
- how a breaking change is announced: a `CHANGELOG.md`, release notes, an "Upgrading" section in
  `docs/install.md`, a log line at start;
- whether a removed or renamed setting fails loudly at start or keeps working for a deprecation
  period;
- downgrades: supported, refused at start (the DB is newer than the code), or "restore your
  backup";
- backups: does Bears back up its database before migrating, or tell the user to;
- skipping versions (0.3 → 0.7 in one pull): guaranteed to work.

## Answer

Grilled 2026-12-28.

**What counts as breaking.** A change is breaking when someone running Bears must do something by
hand to keep it working: edit `.env` or compose (a public setting from
[Which settings are Bears's public configuration?](13-configuration-surface.md) removed,
renamed, or changed in meaning or format; a mount target moved; a required change to the compose
snippet), or lose a guarantee they relied on. A DB schema change alone is **not** breaking:
migrations run automatically at start.

**Version policy.** Before 1.0: breaking changes only in a minor bump (0.3 → 0.4); a patch bump
(0.3.1 → 0.3.2) never breaks anything. After 1.0: ordinary semver.

**Announcing changes.**
- A root `CHANGELOG.md` (Keep a Changelog), one section per version, with a **Breaking**
  subsection first whenever there is one.
- That section is the GitHub release notes; the release checklist checks the tag's section
  exists.
- `docs/install.md` gets one generic "Upgrading" section: pull, up, and read the Breaking entries
  of every version you skip.
- At start Bears logs its version, and, when it migrated, "migrated database from X to Y". No
  separate breaking-change log line: the start refusals below cover what needs action.

**Removed or renamed settings** refuse start and name the replacement, for every future rename,
with no deprecation period or alias (at least until 1.0; revisit then). So every rename is
breaking and takes a minor bump. The removed-names list from issue 13 is append-only, so a name
removed in 0.5 still refuses start in 0.7.

**Downgrades are not supported.** Before migrating, Bears reads the database's revision; if the
code doesn't know it (the database is newer), it refuses to start: "This database was written by
a newer Bears (rev X). Run that version again, or restore the backup taken before the upgrade."
This replaces today's cryptic Alembic "Can't locate revision". The existing `downgrade()`
functions stay as a dev tool, with no user promise.

**Backups.** When migrations are pending, Bears first copies `bears.db` with SQLite's online
backup to `/app/state/backups/bears-<old version>-<timestamp>.db`, keeps the newest 3, and logs
the path. If the copy fails (disk full, ...), it refuses to migrate. `docs/install.md` also tells
users to back up `/app/state` themselves, and says upgrades never touch the music folders.

**Skipping versions is guaranteed** (0.3 → 0.7 in one pull). Migrations stay one linear chain; a
shipped migration is never edited, squashed or deleted. A test migrates to head from a snapshot of
each released version's database, starting with the first public release; each release adds its
snapshot (a release-checklist step).
