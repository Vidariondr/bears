# Map: Going public

Label: wayfinder:map

## Destination

A **launch spec**: every decision needed to put Bears on GitHub (canonical) with images on ghcr,
installable by a stranger from the README, and to keep developing it with outside issues and
PRs. It is split into ordinary `.scratch` build issues. Publishing itself happens after the map, as those issues.

## Notes

- Audience: ready for strangers (a person from r/selfhosted can install it and file a useful
  bug), not announced. First real install: the user's own server (the Forgejo host), beside
  their Navidrome and gluetun + slskd, from the published `docker-compose.yml` + a ghcr image,
  no repo checkout on the server.
- Settled while charting:
  - GitHub is the canonical home (issues, PRs, Actions, ghcr).
  - Keep the 504-commit history if the history scan comes back clean; otherwise squash.
  - Default release shape: semver tags build `:X.Y.Z` + `:latest`, main builds `:edge`,
    multi-arch (amd64 + arm64), and users update by hand. Details are a ticket.
  - The agent workflow (`.scratch`, `/implement-spec`, `/manual-test`, hook, CLAUDE.md resume
    point) is in scope to change.
- Never push to a public remote after a bare `git add -A`: private files (`.env`, VPN configs,
  `test_music/`) sit untracked in the working tree. (`gluetun.yaml` was deleted 2026-12-26.)
- Every session: grilling tickets call the Skill tool for "grilling" and "domain-modeling".
- Research findings live on `research/<name>` branches (never merged), pointed at from their
  ticket. They must never quote a secret's value, only its location and kind.

## Decisions so far

- [Is the git history safe to publish?](issues/01-history-safe-to-publish.md): no secrets or
  media; only the maintainer's ListenBrainz username and OS username need a filter-repo pass,
  or acceptance.
- [What do Bears's dependencies' licenses allow?](issues/07-dependency-licenses.md): mutagen
  makes the shipped whole GPL, so GPL-3.0/AGPL-3.0 fit cleanly; the image's GPL ffmpeg brings a
  source duty; several API terms bite (AcoustID filed as importer issue 51).
- [What can someone do to a Bears instance?](issues/09-attack-surface.md): anyone who reaches
  the port fully controls it (listens on all interfaces), and DNS rebinding, CSRF and a cover-type
  XSS reach it from outside; the core hardening (paths, args, React) holds.
- [What can GitHub Actions run, and how are images published to ghcr?](issues/05-ci-ghcr-facts.md):
  all the checks run under Nix on free runners (~15–20 min, not through the hook as it is);
  native arm runners are free; metadata-action gives the tags; attestations are cheap; fork PRs
  use `pull_request`.
- [Where do issues live once Bears is public?](issues/02-where-issues-live.md): GitHub Issues
  only, from the cutover; specs stay repo markdown; open issues migrate, closed don't; today's
  triage labels plus area labels and `manual-check-pending`; agents use `gh` as the maintainer.
- [What does the public repo contain?](issues/03-what-ships.md): rewrite history (usernames
  replaced, no re-signing, `main` only); the manual-test environment is never public, now or in
  history, and moves to a private repo in gitignored `private/` with a maintainer workflow
  guide; specs move to `docs/specs/`, `.scratch` issues leave the tree; agent tooling ships;
  `.gitignore` hardened plus gitleaks.
- [How open is Bears to outside contributions?](issues/04-contribution-policy.md): PRs on
  anything (issue first advised for big ones); green CI is the bar, architecture rules via a
  PR checklist; no CLA/DCO; short custom CoC; no response-time promise; `ready-for-human` is
  the maintainer's; root `CONTRIBUTING.md`, issue forms with blank issues allowed.
- [What do CI and releases look like?](issues/06-ci-release-pipeline.md): one
  `scripts/check <part>` list for hook and CI; the hook stays mandatory; CI always runs three
  parallel jobs; a pre-launch flake shakedown; hand-pushed `vX.Y.Z` tags checked against
  `pyproject.toml`; native multi-arch images gated on green checks plus a boot check;
  provenance + SBOM + `actions/attest`; SHA-pinned actions; Dependabot; a GPL source bundle per
  release.

## Not yet specified

- **README and install docs for strangers**: what a first-time user needs (prereqs: their own
  Navidrome, optional slskd/VPN; folder ownership/PUID; the AcoustID key; MusicBrainz contact),
  screenshots, the "what Bears will never do to your library" promise (PID rule). Hangs on
  what ships, the release shape and the license.
- **Upgrades for users**: migrations run on start, so how a breaking DB/config change is
  announced (changelog, release notes, version policy before 1.0) and whether downgrade
  is ever supported.
- **Configuration surface**: which `.env` keys are public API that must stay stable, and the
  dev-only ones (`BEARS_MODULE_*`) that need to be hidden or documented. Keys only the
  manual env reads move to the private repo (issue 03).
- **GitHub repo settings**: branch protection vs the local hook (does the maintainer push
  straight to main?), required checks (CI's `fast`/`pytest`/`smoke` jobs, always run: issue 06),
  who can trigger CI on fork PRs, Discussions on/off. The contribution policy (issue 04) wants
  CI as the PR gate.
- **Testing an outside PR by hand**: how the private `/manual-test` and manual env (issue 03)
  run against a fork's branch safely (running untrusted code on the machine with your VPN, slskd and library).
- **Staying within the metadata APIs' terms in public**: Deezer forbids local copies of
  covers and needs an approved app; iTunes artwork is promo-only; the MusicBrainz/ListenBrainz
  User-Agent should default to the GitHub repo with the real version; Discogs' terms are still
  unread. Which of these block launch and which become README caveats. (Facts: issue 07.)
- **The publish cutover itself**: the order of steps (scan → clean → license → push → first
  release → install), as a checklist issue once the rest is decided. Issue 03's answer drafts
  the repo side: extract the private repo → clean the tree → filter-repo → gitleaks → push. Includes the tracker
  switch and open-issue migration (issue 02's answer).

## Out of scope

- Turning Forgejo into a mirror of GitHub, or retiring it: the user handles it themselves.
- Announcing Bears (r/selfhosted, awesome-selfhosted) and handling an inflow of users: a later
  effort.
- Doing the publish: this map ends with the spec; the build issues do it.
