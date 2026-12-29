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

**Status:** resolved (implemented 2026-12-29)

**Category:** housekeeping

## Comments

2026-12-29 (implementer): the seven manual-env paths are deleted (the private repo holds them),
with 14's `scripts/manual-env` shim and `/manual-test` stub; the listed docs, tests and READMEs
say "the maintainer tests by hand"; `CLAUDE.md` lost the VPN/slskd line and the
`scripts/manual-env check` step (now: build the image and run `scripts/ci/image-boot-check`).
Specs and the Library map are in `docs/specs/` (references rewritten; `scripts/issues` and
`check-issue-status` read them there); the going-public map and the launch spec stay in
`.scratch` (they go to `private/` at the cut). `.gitignore` hardened, `.scratch/` included
(tracked files stay tracked; a new one needs `git add -f`); `.dockerignore` is now an allowlist
of the Dockerfile's COPY sources (image built and boot-checked healthy). The ListenBrainz
username is gone from the tree. `test_public_tree.py` checks the grep and the ignore rules.
