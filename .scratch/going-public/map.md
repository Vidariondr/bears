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
  ticket. The ones from before the cutover stay on Forgejo; new ones are pushed to GitHub. They must never quote a secret's value, only its location and kind.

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
- [Which license does Bears use?](issues/08-license.md): AGPL-3.0-or-later, copyright "The
  Bears contributors"; root `LICENSE` + SPDX fields + OCI label, no file headers; generated
  frontend third-party notices; one neutral responsible-use line in the README.
- [What security posture does Bears launch with?](issues/10-security-posture.md): no login
  (trusted network or an auth proxy); compose still publishes on all interfaces, with a
  warning; rebinding, CSRF, cover XSS, SSRF, log redaction, slskd escaping, minimal headers, a
  required Navidrome password and a pinned uv all land before launch; all GitHub security
  features on; SECURITY.md scopes reports to reaching Bears without access to its port.
- [What GitHub repo settings does Bears launch with?](issues/11-repo-settings.md): the
  maintainer pushes straight to `main` (bypass); outside PRs are squash-only with the three
  checks + image required, not strict; first-timers' runs need approval; Discussions (Q&A,
  Ideas); `v*` tags locked; immutable draft-first releases; ghcr flipped public after the first
  release; applied from a cutover checklist.
- [What does the README tell a stranger?](issues/12-readme-for-strangers.md): a short README
  (pitch, screenshots from a seeded fake library, a no-login warning, a library promise),
  with full setup in `docs/install.md` and dev docs in `CONTRIBUTING.md`; a copy-paste
  service block whose `.env` holds only secrets, checked against the reference files by a docs
  test; Navidrome 0.66 re-verification and AcoustID issue 51 block launch; the User-Agent
  defaults to the repo URL.
- [Which settings are Bears's public configuration?](issues/13-configuration-surface.md):
  `BEARS_*` names only (no unprefixed fallback); Navidrome URL/username/password required, the
  rest optional; `BEARS_ACOUSTID_USER_KEY` and a public `BEARS_DISABLED_MODULES` replace the old
  names; the paths are dev-only and the mount targets public; unknown names warn, removed names
  and bad values refuse start; settings set in the app are user data, never set from the
  environment.
- [How do upgrades work for someone running Bears?](issues/14-upgrades-for-users.md): before
  1.0 only minors break (breaking = the user must act; schema changes aren't); `CHANGELOG.md`
  with a Breaking section is the release notes; renames refuse start, never aliased; downgrades
  refused at start; an automatic pre-migration DB copy (keep 3); skipping versions guaranteed,
  tested from every released schema.
- [What do the metadata APIs' terms require of a public, self-hosted Bears?](issues/15-metadata-api-terms.md):
  Deezer's 2026 terms forbid local cover copies, own-player previews and use without an
  approved app; iTunes art is store-promo only; Discogs images are personal-use with required
  attribution; peers (beets, Navidrome, Harmony) use them anyway and say nothing.
- [How does the maintainer hand-test an outside PR safely?](issues/17-testing-outside-prs.md):
  review first (read only, tooling files line by line, auto-labelled `touches-tooling`), then
  hand-test that exact commit before merge via a private `scripts/pr-checkout`; no sandbox
  mode; agents read unreviewed PRs only.
- [Which metadata-API terms block launch?](issues/16-metadata-terms-at-launch.md): the terms
  bind each user who runs Bears; Deezer and iTunes are kept as they are, with caveats; Discogs
  attribution and a "Services Bears calls" section in `docs/install.md` block launch; a
  per-source off switch and Deezer-refusal messaging are backlog.
- [What is the cutover's order, and how does it split into build issues?](issues/18-cutover-checklist.md):
  the launch spec `.scratch/launch/spec.md` with 20 slices; everything a stranger sees lands on
  Forgejo before the push; the repo is public from the first push; the tracker switch sits inside
  the cut; settings, the shakedown and `v0.1.0` come after; AcoustID 51 is fixed now, outside the
  launch.

## Not yet specified

Nothing. The map was complete on 2026-12-28: the way is clear, and the work continues as the
launch spec's build issues (`.scratch/launch/`).

## Out of scope

- Turning Forgejo into a mirror of GitHub, or retiring it: the user handles it themselves.
- Announcing Bears (r/selfhosted, awesome-selfhosted) and handling an inflow of users: a later
  effort.
- Built-in auth (a password or token, or trusting a proxy's auth header): Bears launches
  without a login (issue 10); auth is a later effort.
- Doing the publish: this map ends with the spec; the build issues do it.
- A settings pass (more settings; which become editable in the app): after launch, a backlog
  issue filed at cutover ([Which settings are Bears's public configuration?](issues/13-configuration-surface.md)).
