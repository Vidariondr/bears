# 09: GitHub automation, written blind

**What to build:** Everything under `.github/` that [What do CI and releases look like?](../../going-public/issues/06-ci-release-pipeline.md),
[What GitHub repo settings does Bears launch with?](../../going-public/issues/11-repo-settings.md) and
[How does the maintainer hand-test an outside PR safely?](../../going-public/issues/17-testing-outside-prs.md) decided. It
can't run until the push; slice 19 makes it green.

- `ci`: on `pull_request` and push to `main`; jobs `fast`, `pytest`, `smoke` via
  `nix develop -c scripts/check <part>`, always full; Nix/uv/pnpm caches; `git diff --check`
  against the base; gitleaks.
- Image job `needs:` the three: PRs build amd64 only and run the boot check (empty folders, must
  reach `healthy`); `main` pushes `:edge`; a `vX.Y.Z` tag (refused unless on `main`, matching
  `pyproject.toml`, with a `CHANGELOG.md` section) pushes `:X.Y.Z`, `:X.Y`, `:latest`; amd64+arm64 on
  native runners; frontend stage `FROM --platform=$BUILDPLATFORM`; gha cache; provenance, SBOM,
  `actions/attest`. Releases: a **draft** GitHub Release with the `apt-get source` GPL bundle (split
  over 2 GB) and package manifest; `:edge` gets the manifest and a snapshot.debian.org pointer.
- `touches-tooling` labeler on `pull_request_target`, reading only the changed-file list.
- `dependabot.yml` as decided (uv, npm `/frontend`, github-actions, docker weekly grouped, 7-day
  cooldown; nix monthly).
- Every action pinned to a full SHA with a version comment; `permissions: contents: read` default.

**Blocked by:** 08

**Status:** resolved (implemented 2026-12-28)

**Category:** enhancement

## Comments

Built 2026-12-28, untested on GitHub (actionlint clean; slice 19 makes it green):

- `.github/workflows/ci.yml` (checks, `release-check`, `image <arch>`, `publish`, `sources`),
  `.github/actions/dev-shell/`, `.github/workflows/labeler.yml` + `.github/labeler.yml`,
  `.github/dependabot.yml`; shell steps in `scripts/ci/` (`check-commits`, `check-release-tag`,
  `image-boot-check`, `image-sources`), tested in `backend/bears/tests/test_scripts_ci.py`.
- The image uses a hand-written native matrix + `imagetools create`, not `docker/github-builder`:
  the boot check has to run on each arch's image before anything is pushed, between the build and
  the push, which the reusable workflow doesn't allow.
- `:edge`'s package manifest and snapshot.debian.org pointer are a workflow artifact
  (`edge-packages`, kept 90 days); a release's are draft-Release assets.
- Required checks for slice 18's ruleset: `fast`, `pytest`, `smoke`, `image amd64`.
