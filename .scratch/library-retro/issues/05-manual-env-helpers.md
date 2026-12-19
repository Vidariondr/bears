# 05: manual-env helpers for the Library

**Status:** ready-for-agent

**Blocked by:** 04 (if 04 seeds the stars, `star` is only needed for extra albums)

From the Library build's retro (2026-12-19). During `/manual-test` the agent had no `jq` or
`python3` outside the dev shell and hand-wrote curl sequences. Add to `scripts/manual-env`
(and its `help`): `star ALBUM` (star an album in Navidrome by name) and `edits` (Bears' Library
edit history: id, label, undone, undo_of). Mention both in `.claude/skills/manual-test`.
