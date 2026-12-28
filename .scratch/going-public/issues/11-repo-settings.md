Type: grilling
Status: resolved

# What GitHub repo settings does Bears launch with?

## Question

With CI decided (issue 06: three always-run jobs `fast`/`pytest`/`smoke`, the image job gated on
them, the hook still mandatory locally) and the contribution policy (issue 04: green CI is the PR
bar): does `main` get branch protection or a ruleset, and does the maintainer still push straight
to `main` or go through PRs? Which checks are required? Which fork-PR workflow approval setting
(new-to-GitHub first-timers, all first-timers, all outside contributors)? Discussions on or off,
merge methods (squash/merge/rebase), auto-delete branches, tag protection for `v*`, and who may
make the ghcr package public (a one-way switch) and when.

## Answer

Grilled 2026-12-28.

- **Maintainer flow:** the maintainer keeps pushing straight to `main`; the mandatory hook stays
  the gate and CI on push to `main` the backstop. Only outside contributors go through PRs.
- **`main` ruleset** (default branch): block deletion and force-push; require a PR with **0
  approvals**; required checks `fast`, `pytest`, `smoke` and the image job (PR amd64 build + boot
  check). **Not strict** (no "up to date before merging"): the maintainer pushes often, so strict
  would force an update + 15–20 min re-run on nearly every PR; a semantic clash breaks `main` for
  one fix commit, caught by push CI, with `:edge` and releases gated on green. On a risky PR the
  maintainer clicks "Update branch" by hand. Merge queue looks org-only: verify when applying.
  CodeQL is not a required check. Bypass: repository-admin role, mode "always". No signed-commit
  rule, no linear-history rule (the maintainer's merge commits stay legal).
- **Fork PR workflows:** approval required for **all first-time contributors**.
- **Merge methods:** squash only (PR title + description as the message; GitHub signs it and adds
  `Co-authored-by`). Auto-delete head branches on, "always suggest updating PR branches" on,
  auto-merge off. Merge commits can be re-enabled later for a large PR worth its commits.
- **Tags:** a `v*` tag ruleset blocks create/update/delete, maintainer bypass only.
- **Discussions on**, categories **Q&A** and **Ideas** only (General, Show and tell, Polls,
  Announcements deleted). Issue `config.yml` gets a "Questions and help → Discussions" contact link
  beside the security link (this settles issue 04's waiting link). Blank issues stay allowed; the
  "Feature idea" form stays for concrete proposals. Same CoC and no-response-time line apply.
- **Releases:** immutable releases on, so the release workflow creates a **draft** Release,
  attaches the GPL source bundle + manifest, and the maintainer edits the notes and publishes
  (refines issue 06's "creates a Release"). Verify notes stay editable once published.
- **Actions:** default `GITHUB_TOKEN` read-only; "allow Actions to create/approve PRs" off;
  "require actions pinned to a full SHA" on if a personal repo offers it.
- **Off:** Wiki, Projects, Sponsorships.
- **ghcr:** `:edge` creates the package private. The maintainer flips it public by hand (one-way)
  as a cutover step right after the first `vX.Y.Z` image is pushed and before the first install on
  their own server, so that install proves an anonymous `docker pull`. The OCI `source` label links
  package to repo.
- **Applying:** a checklist in the cutover build issue, applied by an agent with `gh api` where the
  API allows (maintainer approves); the ghcr flip and anything API-less stay manual steps. No
  settings-as-code.
