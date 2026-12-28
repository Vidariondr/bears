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
