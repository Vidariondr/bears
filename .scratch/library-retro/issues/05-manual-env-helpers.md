# 05: manual-env helpers for the Library

**Status:** resolved (2026-12-20)

**Blocked by:** 04 (if 04 seeds the stars, `star` is only needed for extra albums)

From the Library build's retro (2026-12-19). During `/manual-test` the agent had no `jq` or
`python3` outside the dev shell and hand-wrote curl sequences. Add to `scripts/manual-env`
(and its `help`): `star ALBUM` (star an album in Navidrome by name) and `edits` (Bears' Library
edit history: id, label, undone, undo_of). Mention both in `.claude/skills/manual-test`.

## Comments

**2026-12-20, done.** `scripts/manual-env star ALBUM` (every album of that name, any case; one
line with the reason when there's none or Navidrome is down) and `scripts/manual-env edits`
(id, undone, undo of, label; newest first), both in `help` and in the `/manual-test` skill.
Tried against a real `up --offline`: the seed had starred all five albums (04), `star two rooms`
starred Drift Unit's album, and after a Gather and its Undo through the API, `edits` printed:

```
Edits (2), newest first:
  id  undone  undo of  label
  2   -       1        Undo: Gather into one folder
  1   yes     -        Gather into one folder
```
