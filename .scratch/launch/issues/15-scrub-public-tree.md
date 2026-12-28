# 15: Scrub the public tree

**What to build:** From [What does the public repo contain?](../../going-public/issues/03-what-ships.md): delete the
manual-env paths from the tree; remove every manual-env path, command and case reference (CLAUDE.md
incl. the `scripts/manual-env check` step, the two skills, `docs/agents/issue-tracker.md`,
`docs/matching.md`, `docs/navidrome-pid.md`, `docs/navidrome-tags.md`, `test_live_matching.py`,
`test_candidate_sources.py`, `smoke/server.py`, the AcoustID and MusicBrainz fixture READMEs,
`.githooks/pre-commit`, `.dockerignore`), keeping a generic "the maintainer tests by hand" and dated
facts; CLAUDE.md loses the gluetun container, "the user's VPN" and the Forgejo host; each spec and
map moves to `docs/specs/<feature>.md` / `<feature>-map.md` with references rewritten; `.gitignore`
hardened (`.env.*` with `!.env.example`, `gluetun*`, `*.ovpn`, `wg*.conf`,
`.claude/settings.local.json`, `.claude/worktrees/`, `.claude/scheduled_tasks.*`, audio outside
`backend/bears/tests/fixtures/`, `private/`, `.scratch/`); `docs/agents/prototype.md` and the
research-branch note point at GitHub. `.scratch` issues stay until the cut (17).

**Acceptance:** `git grep` for `manual-env`, `manual_env`, `gluetun`, the ListenBrainz and OS
usernames finds nothing outside dated prose the issue lists.

**Blocked by:** 14

**Status:** ready-for-agent

**Category:** housekeeping
