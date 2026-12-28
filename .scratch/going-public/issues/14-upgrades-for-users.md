Type: grilling
Blocked by: 13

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
