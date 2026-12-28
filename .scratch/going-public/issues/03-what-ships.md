Type: grilling
Status: resolved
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

## Answer

Grilled 2026-12-28.

**History.** Rewrite it with one `git filter-repo` pass on a fresh clone, before the first push:
replace the ListenBrainz username and the OS username, and drop the manual-test environment's
paths (below) from every commit. Old commits aren't re-signed; every commit from the first
public push on is. Prose in old commits that mentions the manual env (old `CLAUDE.md`s,
`.scratch` issues, the gluetun container name) stays: "never public" covers the tooling, not
mentions of it. Only `main` is pushed; delete the `worktree-agent-*` branches first;
`prototype/*` and `research/*` stay on Forgejo, and new ones go to GitHub from the cutover
(update `docs/agents/prototype.md` and this map's research-branch note).

**The manual-test environment is never public, now or in history.** That's
`docker-compose.manual.yml`, `scripts/manual-env`, `docs/manual-test-cases.md`,
`backend/bears/tests/manual_env/`, `.claude/skills/manual-test/`,
`.scratch/manual-env-real-music/` and `.scratch/manual-test-no-resets/`.
- It moves to a **private Forgejo repo**, extracted with its history (`filter-repo --path` on a
  separate clone) and cloned into a gitignored `private/` folder in the public checkout. It
  carries its own `.claude/skills/manual-test`, its two specs, and the Python package renamed
  to a top-level `bears_manual`, run with `PYTHONPATH=backend:private`.
- **This map and its tickets move into `private/` at the cutover**, not into `docs/specs/`.
  The build issues filed on GitHub stand on their own.
- The private repo also gets a **maintainer workflow guide**: the whole loop of
  spec → implement → debug → review → manual test → release, showing which skills and scripts
  each step uses, both public and private. It's written as one of the cutover's build issues.
- Public pytest and the hook never touch `private/`. The private repo runs its own tests.
  `bears.tests.smoke` stays public as the one interface the private repo uses. A core change
  that breaks the private repo gets fixed there, and contributors never see it.
- What the public repo says about manual testing is generic only: "the maintainer tests by hand".
  It keeps the `manual-check-pending` label and dated research facts ("checked against
  Navidrome 0.65 on 2026-12-18"). Every path, command and case reference is removed:
  `CLAUDE.md` (also the "run `scripts/manual-env check`" step), the two skills that mention it,
  `docs/agents/issue-tracker.md` (its manual-test-cases conventions move to the private repo),
  `docs/matching.md`, `docs/navidrome-pid.md`, `docs/navidrome-tags.md`, `test_live_matching.py`,
  `test_candidate_sources.py`, `smoke/server.py`, the AcoustID and MusicBrainz fixture READMEs,
  `.githooks/pre-commit` and `.dockerignore`. The ListenBrainz username leaves the tree along
  with `docs/manual-test-cases.md`.

**Specs and `.scratch`.** Each spec and map moves to `docs/specs/<feature>.md` (maps go to
`docs/specs/<feature>-map.md`), and the ~20 references to them are rewritten. At the cutover
every `.scratch/*/issues/` file and the other non-spec leftovers (e.g.
`cover-art/review-findings.md`) are deleted from the tree: open issues move to GitHub
([Where do issues live once Bears is public?](02-where-issues-live.md)) and closed ones live in
history. `.scratch/` then becomes gitignored local scratch space.

**Ships as it is, or with edits:**
- The agent tooling ships: `CLAUDE.md`, `CODING_STANDARDS.md`, `docs/agents/`, `.claude/skills/`
  (minus `manual-test`) and `GLOSSARY.md`. `CLAUDE.md` loses the maintainer's private setup (the
  gluetun container, "the user's VPN", the Forgejo host). The issue-tracker parts change as
  issue 02 says.
- Unchanged: `.out-of-scope/`, `docs/research/`, the test fixtures (apart from the README lines
  above), and `scripts/` (`dev`, `screenshot`, `smoke-check`, `check-*`). `scripts/issues` and
  `check-issue-status` are replaced as issue 02 says.

**Guards against committing private files.** The repo's own `.gitignore` takes on what today
only the maintainer's personal excludes cover, plus:
- `.env.*` with `!.env.example`
- `gluetun*`, `*.ovpn`, `wg*.conf`
- `.claude/settings.local.json`, `.claude/worktrees/`, `.claude/scheduled_tasks.*`
- audio files (`*.mp3 *.flac *.m4a *.ogg *.opus`) except under `backend/bears/tests/fixtures/`
- `private/` and `.scratch/`

gitleaks runs in the pre-commit hook and in CI.

**Cutover order (a draft for the cutover checklist):**
1. Extract the private repo.
2. Clean up the current tree: move specs, edit the docs and `CLAUDE.md`, harden `.gitignore`,
   add gitleaks.
3. Do one filter-repo pass on a fresh clone: replace the usernames, remove the manual-env
   paths, keep only `main`.
4. Run gitleaks on the result.
5. Push.
