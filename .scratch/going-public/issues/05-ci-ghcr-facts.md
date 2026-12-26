Type: research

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
