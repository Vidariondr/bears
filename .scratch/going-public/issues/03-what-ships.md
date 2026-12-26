Type: grilling
Blocked by: 01, 02

# What does the public repo contain?

## Question

Of `CLAUDE.md`, `CODING_STANDARDS.md`, `docs/agents/`, `.claude/`, `.scratch/`, `.out-of-scope`,
`.manual-env`, `docker-compose.manual.yml`, `docs/manual-test-cases.md`, `docs/research/`, test
fixtures and `scripts/` (manual-env, screenshot, issues), which ship publicly as they are, which
get edited first, and which leave the public tree (and, if needed, its history)? What goes in
`.gitignore` so private files can't be committed by accident (`gluetun.yaml`, `test_music/`)?

Also from the history scan (issue 01): rewrite the history to drop the ListenBrainz username and
the OS username (filter-repo; about 430 commits lose their signatures, re-sign or not?), or
accept them and fix only the current tree?
