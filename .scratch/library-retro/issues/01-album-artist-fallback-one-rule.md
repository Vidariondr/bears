# 01: One album-artist fallback rule for grouping, layout and the PID check

**Status:** ready-for-agent

**Blocked by:** None

From the Library build's retro (2026-12-19). Grouping (`core/library/grouping.py`), the folder
layout (`core/library_layout.py`) and the PID check (`_PID_FIELDS` in `core/tags.py`) each
handled a file with no album-artist tag their own way. The review fixes P1/P5 (commits on
`library`, `git log --grep "review P1"`) aligned them, but nothing keeps them aligned, and
`docs/navidrome-pid.md` doesn't mention the fallback.

1. **Check it first.** Confirm against Navidrome's source or a real instance
   (`scripts/manual-env`, a file with no album-artist tag) that Navidrome's album artist falls
   back Separate album artists → album artist → track artist, and that the three places above
   now follow the same order. Quote the evidence here under `## Comments`. If Navidrome does
   something else, that's the bug to fix instead.
2. Write the rule in `docs/navidrome-pid.md`, with its source.
3. Add one test that feeds the same tag sets (album artist set, only Separate album artists,
   only track artist, none) to the album key, the layout path and the PID check, and fails when
   they disagree.
