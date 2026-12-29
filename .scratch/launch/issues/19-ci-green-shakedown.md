# 19: CI green and the flake shakedown

**What to build:** Make slice 09's workflows pass on GitHub, then the shakedown from
[What do CI and releases look like?](../../going-public/issues/06-ci-release-pipeline.md): pytest pinned to 4 cores under
load locally, then ~10 `workflow_dispatch` CI runs; fix every flaky test at the root (wait on the
event, not a deadline). Takes in housekeeping 12 (downloader tests fail under load). Checks whether
`docker/github-builder` can push to ghcr with `GITHUB_TOKEN` (else a native matrix +
`imagetools create`) and whether Dependabot bumps `COPY --from` images.

**Blocked by:** 17

**Status:** ready-for-agent

**Category:** housekeeping

## Comments

- From the launch code review (2026-12-29): the `image` job boot-checks a `load: true` build,
  then on a push builds again from the gha cache and pushes that by digest, so the pushed digest
  isn't necessarily the image the boot check ran. On GitHub, verify it is: compare the loaded
  image's id with the pushed one's config digest (`docker buildx imagetools inspect` of the digest),
  and if they differ, push the checked image itself (e.g. `docker push` of the loaded one, or
  boot-check the pushed digest) rather than a rebuild.
