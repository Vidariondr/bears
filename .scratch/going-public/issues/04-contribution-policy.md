Type: grilling
Status: resolved
Blocked by: 02

# How open is Bears to outside contributions?

## Question

What may outsiders send and how is it handled: PRs on anything, PRs only on issues the maintainer
has accepted, or issues only? What do CONTRIBUTING, the issue/PR templates and a code of conduct
say, how does an outside PR meet the hook's bar (Nix dev shell, smoke check) and the
architecture rules (module boundary, Navidrome PID rule), does it need a CLA/DCO, and what is
the maintainer's promise about response times?

## Answer

Grilled 2026-12-28.

- **What outsiders may send:** issues and PRs on anything. CONTRIBUTING suggests an issue first
  for a big change ("saves you work if it's not a direction Bears is going; PRs that don't fit
  may be closed"); it's advice, not a gate.
- **Labels:** the five triage labels stay as named (issue 02), each gets a one-line GitHub label
  description, and CONTRIBUTING has a short "what the labels mean" section. GitHub's
  `good first issue` is added for small, self-contained accepted issues.
  - `ready-for-agent`: fully specified; anyone (or their agent) may take it.
  - `ready-for-human`: **reserved for the maintainer**; its description says so.
  - Claiming: comment "I'll take this" on an issue; the maintainer assigns.
- **The bar:** a green CI run of the same checks as the hook (how: issue 06). Contributors are
  asked, not required, to enable the hook. Nix is the supported setup; without Nix is
  best-effort.
- **Architecture rules** (module boundary, `check_pid_impact`): a PR-template checklist plus
  maintainer review. No new automated check; an import-lint check becomes its own issue only if
  a violation slips through.
- **No CLA, no DCO.** Contributions come in under the project license (GitHub ToS D.6,
  inbound = outbound). Consequence: the license is effectively permanent from the first outside
  PR, so issue 08 also decides "-only" vs "-or-later" knowing that.
- **Code of conduct:** a short custom `CODE_OF_CONDUCT.md` ("be kind, stay on topic; the
  maintainer hides or bans what isn't"), reports via GitHub's "Report content". No Contributor
  Covenant, no alias address.
- **Response time:** no number. "A one-person hobby project; issues and PRs are read when I can;
  a quiet week isn't a no."
- **Templates:** blank issues stay allowed. Issue forms:
  - **Bug**: Bears version/image tag, deployment (compose, Navidrome version), expected vs
    actual, logs.
  - **Feature idea**: the problem, plus an optional proposed solution.
  PR template: linked issue (if any), how it was tested, the architecture checklist. Security
  reports point wherever issue 10 decides; a Discussions link in the issue `config.yml` waits on
  the repo-settings fog.
- **Agent-written PRs:** welcome, no disclosure required; the person opening the PR owns every
  line and says how they tested it.
- **CONTRIBUTING lives at the root:** `docs/contributing.md` is rewritten as `CONTRIBUTING.md`
  for strangers (fixing its stale CLAUDE.md "Testing" pointer, dropping "update CLAUDE.md's
  current state"). That rewrite, the CoC, the templates and the label descriptions are build
  issues in the cutover.
