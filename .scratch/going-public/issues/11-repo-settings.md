Type: grilling

# What GitHub repo settings does Bears launch with?

## Question

With CI decided (issue 06: three always-run jobs `fast`/`pytest`/`smoke`, the image job gated on
them, the hook still mandatory locally) and the contribution policy (issue 04: green CI is the PR
bar): does `main` get branch protection or a ruleset, and does the maintainer still push straight
to `main` or go through PRs? Which checks are required? Which fork-PR workflow approval setting
(new-to-GitHub first-timers, all first-timers, all outside contributors)? Discussions on or off,
merge methods (squash/merge/rebase), auto-delete branches, tag protection for `v*`, and who may
make the ghcr package public (a one-way switch) and when.
