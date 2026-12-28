Type: grilling
Status: resolved
Blocked by: 05

# What do CI and releases look like?

## Question

Using the CI facts: which checks run on every PR and push in Actions (all of the hook, or a
subset), how does the local hook relate to CI (still mandatory for the maintainer?), what
triggers a release (manual tag, release-please, changelog from commits), which tags and
architectures are published, are images signed/attested, and how are dependency updates
handled?

From the CI research (issue 05): decide hook-vs-CI (call the steps separately, or give the hook a
"run everything" switch), the ~15–20 min PR run (cache the Nix store? split pytest?), the flaky
Verification test, `docker/github-builder` vs a hand-written native-runner workflow,
`actions/attest` vs cosign, Dependabot vs Renovate, and the GPL source bundle per release (issue 07).

## Answer

Decided 2026-12-28 by grilling. Facts: issue 05.

- **One list of checks:** the hook's steps move into `scripts/check fast|pytest|smoke|docs|all`
  (`fast` = ruff, `scripts/check-*`, color tokens, frontend lint/build/Vitest; `smoke` =
  frontend build then the smoke check; `docs` = today's docs-only set). The hook only picks parts
  from what's staged and **stays mandatory** for the maintainer; CLAUDE.md's "the hook is the
  check" holds. CI is the shared gate for outside PRs and a backstop for `main`.
- **CI:** `ci` workflow on `pull_request` (never `pull_request_target`) and push to `main`; three
  parallel jobs (`fast`, `pytest`, `smoke`) under `nix develop -c`, **always full** (no path
  filters, docs PRs included; the docs shortcut is local only). Caches: Nix store
  (`cache-nix-action`), uv, pnpm. No xdist, no `-m live`. `git diff --check` against the base.
- **Flakes:** before launch, an AFK build issue runs a shakedown (pytest pinned to 4 cores under
  load locally, then ~10 `workflow_dispatch` CI runs) and fixes every flaky test at the root
  (wait on the event, not a deadline). After launch a flake is a bug with an issue: no retries,
  no `xfail`/skip.
- **Releases:** the maintainer bumps `pyproject.toml` and pushes `vX.Y.Z`. The workflow refuses a
  tag that isn't on `main` or doesn't match `pyproject.toml`, and creates a GitHub Release with
  generated notes the maintainer edits. The app and User-Agent read the version from package
  metadata (no hardcoded `0.1`). Changelog format and pre-1.0 version policy: the "Upgrades" fog.
- **Image:** the image job `needs:` all three check jobs, so nothing is pushed off a red commit.
  Tags via metadata-action: `:X.Y.Z`, `:X.Y`, `:latest` on a release; `:edge` on `main`.
  amd64 + arm64 on native runners with `docker/github-builder`; if it can't push to ghcr with
  `GITHUB_TOKEN`, a hand-written native matrix + `imagetools create`. Frontend stage
  `FROM --platform=$BUILDPLATFORM`; gha layer cache. On PRs: amd64 only, built, not pushed.
- **Boot check:** before any push (and on PRs) the built image runs with empty folders and must
  reach `healthy` (its `/healthz` HEALTHCHECK), else the job fails. `scripts/manual-env check`
  stays manual.
- **Supply chain:** default provenance + `sbom: true` + `actions/attest` on the pushed digest; no
  cosign. README gets a short `gh attestation verify` section. Every action pinned to a full
  commit SHA with a version comment; `permissions: contents: read` by default, each job raises
  only what it needs.
- **Dependency updates:** Dependabot (no Renovate): `uv`, `npm` (/frontend), `github-actions`,
  `docker` weekly, minor/patch grouped per ecosystem, majors alone, 7-day cooldown; `nix`
  monthly. No auto-merge. Pin `uv` (and keep `deno`) to version tags in the Dockerfile; whether
  Dependabot bumps `COPY --from` images is checked on its first run, else bumped by hand. The
  private maintainer workflow guide (issue 03) covers handling Dependabot PRs, including moving
  the Playwright pin by hand on a flake bump.
- **GPL source duty (issue 07):** each release attaches an `apt-get source` bundle of the runtime
  image's packages (split if over 2 GB) plus a package-version manifest. `:edge` gets the manifest
  and a snapshot.debian.org pointer only, and is documented as a dev channel.
- Left to the "GitHub repo settings" fog (no longer waiting on CI): branch protection, required
  checks, the fork-PR approval setting.
