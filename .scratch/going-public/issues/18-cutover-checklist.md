Type: grilling
Blocked by: 16, 17
Status: resolved

# What is the cutover's order, and how does it split into build issues?

## Question

Every other ticket on this map is decided. Turn them into the launch spec's build work:

- the order of the cutover, from the repo side drafted in
  [What does the public repo contain?](03-what-ships.md) (extract the private repo → clean the
  tree → filter-repo → gitleaks → push) through the tracker switch and open-issue migration
  ([Where do issues live once Bears is public?](02-where-issues-live.md)), the repo settings and
  ghcr public flip ([What GitHub repo settings does Bears launch with?](11-repo-settings.md)), the
  first release and the first real install on the maintainer's server;
- the launch blockers collected so far (importer issue 51, Navidrome 0.66 re-verification, the
  security work from [What security posture does Bears launch with?](10-security-posture.md),
  the config renames, the upgrade test, and the Discogs attribution plus "Services Bears calls"
  docs from [Which metadata-API terms block launch?](16-metadata-terms-at-launch.md)) and which must
  land before which cutover step;
- how the decisions split into `.scratch` build issues: which feature folder(s), slice sizes,
  blocking edges, and which are AFK (`ready-for-agent`) versus HITL;
- the backlog issues filed at cutover (the settings pass from ticket 13; the per-source off
  switch and Deezer-refusal messaging from ticket 16);
- the release-checklist steps that recur every release (bump the tested Navidrome version, write
  the `CHANGELOG.md` section, add the DB snapshot to the upgrade test).

## Answer

Grilled 2026-12-28. The launch spec is [`.scratch/launch/spec.md`](../../launch/spec.md), with its 20
build issues in `.scratch/launch/issues/`.

- **Where the build lives:** one feature folder, `.scratch/launch/`. Its spec is an index into this
  map's tickets. At the cut, the spec and this map move into `private/`. Slices still open after the
  push that a stranger could work on migrate to GitHub; private-only slices stay in `private/`.
  This refines ticket 02's "its build issues are filed on GitHub".
- **Public from the first push.** There is no private GitHub rehearsal: a free personal account
  gets neither rulesets nor free arm64 runners on a private repo. Nobody is told, so a few days
  without an image is fine.
- **The gate:**
  - Before the push, on Forgejo: all code blockers, all stranger and contributor docs, the
    Navidrome 0.66 re-verification, `scripts/check` and the workflows (written untested), the
    private-repo extraction, the tree scrub and the maintainer guide (slices 01–16).
  - The cut (17), in this order: the tracker-switch commit, filter-repo, gitleaks, then a public
    repo is created and pushed. The tracker switch happens inside the cut, so no agent works from
    half-switched docs.
  - After the push, before `v0.1.0`: GitHub settings and labels, the issue migration and the
    backlog (18); CI made green plus the flake shakedown (19); the first release, the ghcr flip and
    the first install (20).
- **AcoustID 51** comes out of the launch sequence. It is due 2027-01-01 and is triaged and fixed
  now as an ordinary importer issue; slice 01 waits on it.
- **Names:** `github.com/Vidariondr/bears`, `ghcr.io/vidariondr/bears`. The owner/repo is one
  constant in code. The first release is `v0.1.0` (already in `pyproject.toml`; no tags exist
  yet), and its DB snapshot starts the upgrade test.
- **Recurring release checklist:** it lives in the private maintainer workflow guide (slice 16).
  Two of its steps are enforced by checks: the release workflow refuses a tag that has no
  CHANGELOG section, and a pytest fails when the latest tag has no DB snapshot.
- **Backlog at the cutover:** the settings pass, a per-source off switch, and Deezer-refusal
  messaging. They are filed straight onto GitHub in slice 18, with no `.scratch` files.
- **Building:** the AFK slices go through `/implement-spec` over the launch spec. The HITL slices
  (10, 16, 17, 18, 20) are sessions with the maintainer. The docs slices are drafted by an agent and
  the maintainer reviews their wording.
- **README pitch:** "Bears finds, downloads and tags music for your Navidrome library, and never
  touches a file without asking."
