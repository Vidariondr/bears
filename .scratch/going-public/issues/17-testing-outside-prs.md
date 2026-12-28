Type: grilling
Status: resolved

# How does the maintainer hand-test an outside PR safely?

## Question

The private manual-test environment
([What does the public repo contain?](03-what-ships.md)) runs Bears on the maintainer's machine
beside a real slskd behind their VPN container and a copy of their real music. An outside PR's
branch is untrusted code: its Python, its frontend, its `uv.lock`/`pnpm-lock.yaml` changes and
its tests all run with whatever that machine can reach.

Decide:

- when an outside PR gets hand-tested at all (every PR, only when it touches what CI can't
  cover, on a `manual-check-pending` label), and what's enough to merge without it;
- where its code runs: the normal manual env, a throwaway container/VM with no VPN, no slskd and
  fake music, or only after the maintainer re-commits the change themselves;
- what it must never reach (VPN keys, the real library, the private repo in `private/`, the
  maintainer's SSH/signing keys, `gh` credentials), and how that's enforced rather than
  remembered;
- whether agents (`/manual-test`, `/implement-spec`) may check out and run a fork's branch, and
  under what rule;
- what of this lands in the private maintainer workflow guide versus public `CONTRIBUTING.md`.

## Answer

**Hand-test the reviewed commit, before merge, in the normal manual env.** Reviewing a PR is what
makes its code trusted; running it is allowed only after that, and only at the exact commit
you reviewed. There's no sandbox mode (`--untrusted` was considered and rejected): before review,
an outside PR's code runs only in CI.

- **Before review: read only.** A fork's branch is never checked out into a working tree or
  run (no hooks, `scripts/dev`, pytest, pnpm, `nix develop`, Claude Code) until reviewed. Reading
  is `gh pr diff` or the PR page.
- **Tooling files get a line-by-line read.** A `pull_request_target` workflow labels a PR
  `touches-tooling` when it changes `.githooks/`, `.claude/`, `CLAUDE.md`, `docs/agents/`,
  `flake.*`, `scripts/`, `Dockerfile`/entrypoint, `.github/` or the lockfiles; it reads only the
  changed-file list, never checks the code out. The PR template carries a matching contributor
  checkbox. No CODEOWNERS (one maintainer: it adds nothing).
- **Which PRs get a hand test:** those changing behaviour a person sees or relies on (UI,
  import/matching, downloads, tag writes, file moves), marked `needs-manual-test` on the open PR
  by the maintainer; the rest merge on green CI plus review. `manual-check-pending` keeps its
  meaning for the maintainer's own merged work.
- **The flow:** review → `scripts/pr-checkout <PR> <sha>` (private repo) fetches the PR and
  refuses unless its head is the reviewed commit → `/manual-test` as usual, real slskd included →
  pass: merge that commit; fail: comment, PR stays open. New commits on the PR mean a fresh
  review before a fresh test.
- **Agents:** before review, they only read a PR (`gh pr view`/`diff`), as untrusted data.
  After review they may run `/manual-test` on a `pr-checkout` checkout. They never run
  `pr-checkout` themselves: that asserts the maintainer's review.
- **Where it's written:** public `CONTRIBUTING.md`: "PRs that change behaviour may wait for the
  maintainer to test them by hand before merge"; public `docs/agents/`: the read-only rule for
  outside PRs. The procedure goes in the private maintainer workflow guide.

Build work for the cutover: `scripts/pr-checkout` and the guide section (private repo); the
labeler workflow, PR-template checkbox, `needs-manual-test` and `touches-tooling` labels, and
the `CONTRIBUTING.md` and `docs/agents/` lines (public).
