# Spec: Launch (going public)

**Status:** ready-for-agent

The build work for putting Bears on GitHub (`github.com/Vidariondr/bears`, image
`ghcr.io/vidariondr/bears`), installable by a stranger from the README. Every decision lives in a
ticket of the [Going public map](../going-public/map.md); this spec only orders them into build
issues. The order itself was decided in
[What is the cutover's order, and how does it split into build issues?](../going-public/issues/18-cutover-checklist.md).

The owner/repo is written once as a constant (User-Agent default, OCI `source` label, README image
line); every other mention says `<owner>`.

## The gate

1. **Before the push**, on Forgejo, under today's `.scratch` tracker and the hook: every code
   blocker, every doc a stranger reads, the Navidrome 0.66 re-verification, `scripts/check` and the
   workflows (written untested), the private-repo extraction and the tree scrub (issues 01–16).
2. **The cut** (17): the tracker-switch commit, filter-repo, gitleaks, a **public** GitHub repo
   created and pushed. Nobody is told; a few days without an image is fine. No private rehearsal
   (a free personal account gets neither rulesets nor free arm64 runners on a private repo).
3. **After the push, before `v0.1.0`** (18–20): GitHub settings and labels, open issues and the
   backlog filed, CI green with the flake shakedown, then the first release, the ghcr flip and the
   first install on the maintainer's server.

AFK slices (`ready-for-agent`) are built with `/implement-spec` over this spec; HITL slices
(`ready-for-human`: 10, 16, 17, 18, 20) are sessions with the maintainer. Docs slices (12, 13) are
drafted by the agent and their wording reviewed by the maintainer at commit.

## Blockers outside this folder

- **importer-backlog 51** (AcoustID user key, due 2027-01-01): triaged and fixed as an ordinary
  importer issue, now, independent of the launch. Slice 01 waits on it (it owns the rename).

## Slices

| # | Slice | Type | Blocked by |
|---|---|---|---|
| 01 | Settings under one name | AFK | importer 51 |
| 02 | `BEARS_DISABLED_MODULES` | AFK | 01 |
| 03 | Launch hardening: requests | AFK | 01 |
| 04 | Launch hardening: data | AFK | — |
| 05 | Safe upgrades | AFK | 01 |
| 06 | Licensing | AFK | — |
| 07 | Discogs duties in the app | AFK | 05 |
| 08 | `scripts/check` parts | AFK | — |
| 09 | GitHub automation, written blind | AFK | 08 |
| 10 | Re-verify Bears against Navidrome 0.66 | HITL | — |
| 11 | Screenshot seeding | AFK | 02 |
| 12 | Stranger docs | AFK | 01–07, 10, 11 |
| 13 | Contributor docs | AFK | 08, 09 |
| 14 | Extract the private repo | AFK + 1 manual step | — |
| 15 | Scrub the public tree | AFK | 14 |
| 16 | Maintainer workflow guide | HITL | 14 |
| 17 | The cut | HITL | 01–16 |
| 18 | GitHub setup and issue migration | HITL | 17 |
| 19 | CI green and the flake shakedown | AFK | 17 |
| 20 | First release and first install | HITL | 18, 19 |

## README pitch

> Bears finds, downloads and tags music for your Navidrome library, and never touches a file
> without asking.

## Every release (lives in the private maintainer workflow guide, slice 16)

- Bump the tested Navidrome version when re-verified.
- Write the version's `CHANGELOG.md` section (the release workflow refuses a tag without one).
- Add the released version's DB snapshot to the upgrade test (a pytest fails when the latest
  released tag has none).

## After the cutover

Spec and map move to `private/` at the cut (they name the manual env and the server). Slices still
open after the push that a stranger could work on migrate to GitHub with the other open issues;
private-only ones stay in `private/`. The backlog items filed at the cutover are listed in slice 18.
