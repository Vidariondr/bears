Type: grilling
Status: resolved

# Where do issues live once Bears is public?

## Question

Today every issue, spec and wayfinder map is local markdown in `.scratch/`, and the skills and
checks (`docs/agents/issue-tracker.md`, `scripts/issues`, `check-issue-status`,
`docs/manual-test-cases.md`'s issue references, CLAUDE.md's resume point) are built on that.
Strangers will file on GitHub Issues. Which is the source of truth: GitHub Issues only (with the
tracker doc rewritten for `gh`), GitHub as intake triaged into `.scratch`, or both? And what
happens to the ~190 existing `.scratch` files: migrated, archived, or left as history?

## Answer

Grilled 2026-12-28.

- **GitHub Issues is the only tracker** for bugs, features and backlog items, filed by anyone,
  outsiders, the maintainer and agents alike. No `.scratch` intake copy, no second backlog.
- **Specs stay versioned markdown in the repo**: code comments, module READMEs and
  `docs/importer.md` cite them as design rationale. A spec's build slices are GitHub issues
  linking back to the spec file. Where specs sit in the tree (`.scratch/` or `docs/specs/`) is
  [What does the public repo contain?](03-what-ships.md)'s call.
- **This map finishes locally** in `.scratch/going-public/`; its build issues are filed on GitHub.
- **Migration at cutover**: only issues still open on publish day (17 `needs-triage` today) are
  recreated on GitHub, body kept plus a line naming the old path. Closed issues aren't
  recreated; git history keeps them whatever 03 decides about the tree.
- **`.scratch` stays the tracker until the cutover.** The switch is one build issue in the
  cutover: rewrite `docs/agents/issue-tracker.md` (its issue-writing conventions carry over;
  the storage parts become `gh`) and `docs/agents/triage-labels.md`, replace `scripts/issues`
  with a `gh` query, retire `scripts/check-issue-status` and its hook step, update the
  `/manual-test` and `issues` skills and CLAUDE.md's pending-work pointer.
- **Labels**: the five triage labels as today (`needs-triage`, `needs-info`, `ready-for-agent`,
  `ready-for-human`, `wontfix`); "resolved" becomes closed; `manual-check-pending` replaces
  `resolved (implemented <date>; manual check pending)`, the issue stays open until
  `/manual-test` closes it; area labels `importer`, `library`, `discovery`, `downloader`,
  `audio-editor`, `housekeeping` replace the `<feature>-backlog/` folders; future wayfinder
  maps use `wayfinder:*` labels with native sub-issues and blocking.
- **Access**: `gh` is added to `flake.nix` (it is on neither the host nor the dev shell today);
  agents use it signed in as the maintainer (`! gh auth login` once). No bot account or
  scoped token until someone else triages.
