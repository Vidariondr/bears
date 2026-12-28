Type: grilling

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
