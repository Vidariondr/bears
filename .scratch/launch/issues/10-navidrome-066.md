# 10: Re-verify Bears against Navidrome 0.66

**What to build:** From [What does the README tell a stranger?](../../going-public/issues/12-readme-for-strangers.md):
re-read 0.66's changelog and PID config against `docs/navidrome-pid.md` (update its dated facts),
move the manual env to 0.66, run `/manual-test`. Each failure is filed as an ordinary backlog
issue; the ones that break a promise get added to this slice's blockers. Done when the README can
say "tested with Navidrome 0.66".

**Blocked by:** None

**Status:** resolved (implemented 2026-12-28)

**Category:** enhancement

## Comments

- 2026-12-28, done on branch `launch-10-navidrome-066` (off `launch` 0440f9f):
  - Navidrome 0.66.0 (released 2026-12-22) changes nothing in the PID system: same defaults
    (`consts/consts.go`), `persistent_ids.go` and `map_participants.go` as v0.65.0, and the
    0.66.0 binary embeds the same default expressions, `mime_types.yaml` and tag aliases
    (`mappings.yaml` only gains `browsable` flags). A retag in place, a rename and an album PID
    change, re-observed on 0.66.0, behave as on 0.65.0. Facts dated in `docs/navidrome-pid.md`
    and `docs/navidrome-tags.md`.
  - `docker-compose.manual.yml` pins `deluan/navidrome:0.66.0` (was `latest`).
  - Found while re-reading the PID config: Navidrome 0.65 pinned the old album PID (with
    `releasedate`) per library on libraries scanned before 0.65, which Bears doesn't read.
    Filed as importer backlog 52 (`needs-triage`); not a promise break (no track gets a new id),
    so not a blocker here.
  - `/manual-test` on 0.66.0: 55 cases (the targeted "Navidrome is 0.66.0" plus the regression
    list), all marked pass by the user, no notes. Bears' log shows only the importer cases were
    exercised in this env (4 Accepts, a Reject and its Undo; no Library edits, Trims or Download
    requests); the user accepted the run as it stands. No failures, so no blockers: the README
    can say "tested with Navidrome 0.66".
