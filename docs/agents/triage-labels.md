# Triage Labels

The skills speak in terms of five canonical triage roles. This file maps those roles to the
GitHub labels on this repo, with the others an issue can carry. `CONTRIBUTING.md` says what each
means to a contributor.

| Label in mattpocock/skills | Label on GitHub     | Meaning                                  |
| -------------------------- | ------------------- | ---------------------------------------- |
| `needs-triage`             | `needs-triage`      | Maintainer needs to evaluate this issue  |
| `needs-info`               | `needs-info`        | Waiting on reporter for more information |
| `ready-for-agent`          | `ready-for-agent`   | Fully specified, ready for an AFK agent  |
| `ready-for-human`          | `ready-for-human`   | Requires human implementation            |
| `wontfix`                  | `wontfix`           | Will not be actioned; the issue is closed as not planned |
| —                          | (closed, completed) | Implemented or answered: closed by `/manual-test` once tried by hand, by a `Fixes #<n>` commit when there's nothing to try by hand, or by hand |
| —                          | `manual-check-pending` | Built, not yet tried by hand: open, with no state label, until `/manual-test` closes it |

An open issue carries exactly one state label (or `manual-check-pending`). The category roles
are GitHub's own `bug` and `enhancement` labels. Each issue also carries one area label:
`importer`, `library`, `discovery`, `downloader`, `audio-editor` or `housekeeping`. A wayfinder
map's children carry `wayfinder:<type>` (`issue-tracker.md`). On pull requests only:
`needs-manual-test` (the maintainer tries it by hand before merging) and `touches-tooling` (set by
`.github/labeler.yml`); `good first issue` marks a small, self-contained issue.

When a skill mentions a role (e.g. "apply the AFK-ready triage label"), use the corresponding
label from this table: `gh issue edit <n> --add-label <new> --remove-label <old>`.
