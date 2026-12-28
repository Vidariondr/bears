# 13: Contributor docs

**What to build:** From [How open is Bears to outside contributions?](../../going-public/issues/04-contribution-policy.md),
[What security posture does Bears launch with?](../../going-public/issues/10-security-posture.md),
[What GitHub repo settings does Bears launch with?](../../going-public/issues/11-repo-settings.md) and
[How does the maintainer hand-test an outside PR safely?](../../going-public/issues/17-testing-outside-prs.md):

- Root **`CONTRIBUTING.md`** rewritten from `docs/contributing.md` for strangers: Stack, Running
  locally (dev-only `BEARS_*_DIR`/`BEARS_DB_PATH`), Testing, Project structure, issue-first advice,
  what the labels mean, claiming, the green-CI bar, Nix supported, agent-written PRs welcome, "PRs
  that change behaviour may wait for the maintainer to test them by hand", no response-time promise.
- **`SECURITY.md`** (threat model, in/out of scope, latest release only, private vulnerability
  reporting only, GHSA credit), **`CODE_OF_CONDUCT.md`** (short, custom).
- `.github/`: issue forms Bug and Feature idea, `config.yml` (blank issues allowed; Discussions and
  security links), PR template (linked issue, how tested, architecture checklist, tooling checkbox).
- `docs/agents/`: the read-only rule for unreviewed outside PRs.

**Blocked by:** 08, 09

**Status:** resolved (implemented 2026-12-28)

**Category:** documentation
