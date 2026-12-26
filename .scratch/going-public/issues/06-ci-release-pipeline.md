Type: grilling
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
