Type: research
Status: resolved

# What can GitHub Actions run, and how are images published to ghcr?

## Question

Facts for the CI/release decision. Can Actions run the pre-commit hook's checks as they are
(the Nix flake via a Nix installer action and its cache; ruff from nixpkgs; pytest; the frontend's
lint/build/Vitest; `scripts/check-*`; the smoke check with its headless browser), and how
long would that take? How is a multi-arch (amd64 + arm64) image of this `Dockerfile` built (QEMU
vs native arm runners, build time with ffmpeg/chromaprint, caching), tagged from semver git tags
plus `:edge` from main, and pushed to ghcr with `GITHUB_TOKEN`? Which supply-chain extras are
cheap to add (provenance/SBOM attestations, cosign, Dependabot/Renovate for uv, pnpm, Actions
and the base image)? How do fork PRs get CI without exposing secrets?

## Answer

Findings: `docs/research/ci-ghcr-facts.md` on branch `research/ci-ghcr-facts` (commit `b77a9a7`,
never merged). It includes a sketch of the three workflow files.

- **Checks in Actions:** every tool comes from `flake.nix` on the free `ubuntu-24.04` runner with
  `DeterminateSystems/nix-installer-action`.
  - The hook can't run as it is: it picks checks from staged files, so in CI it would skip the
    smoke check. Run the steps under `nix develop -c`, or give the hook an "always run
    everything" switch.
  - Measured locally: pytest took 697 s (1586 tests), the smoke check 110 s, and the dev shell
    is about 2.45 GB, all prebuilt in the standard Nix cache. Estimate: about 15–20 min per run.
  - The smoke check's Chromium should work (Playwright disables the sandbox). That is inferred, not yet tried.
  - Likely flaky in CI: `test_verification_http.py::test_a_stop_right_after_a_file_was_kept_doesnt_keep_it_twice`
    (failed once under load).
- **Multi-arch:** native `ubuntu-24.04-arm` runners are free on public repos. Docker recommends the
  `docker/github-builder` reusable workflow; QEMU is "much slower".
  - Build the frontend stage with `FROM --platform=$BUILDPLATFORM`.
  - ffmpeg and chromaprint are apt packages, not compiled.
  - Cache with `type=gha,mode=max`.
  - Unconfirmed: whether `github-builder` can push to ghcr with `GITHUB_TOKEN`.
- **Tags:** `docker/metadata-action@v6`: semver gives `:X.Y.Z` plus `:latest`, and `type=edge`
  gives `:edge`. Pushing needs `packages: write`. A new package starts private, and once public it
  can't go back.
- **Supply chain:**
  - Provenance: build-push-action adds it by default on public repos.
  - SBOM: one line, `sbom: true`.
  - Signing: `actions/attest@v4` or keyless cosign.
  - Dependabot covers uv, pnpm, Actions, Docker and flakes (its `COPY --from` support is
    unconfirmed; Renovate's is documented).
  - Pin `uv:latest`.
- **Fork PRs:** use `pull_request`, which gives forks no secrets and a read-only token, and
  needs approval for first-time contributors. Never `pull_request_target`. CI needs no secrets.
