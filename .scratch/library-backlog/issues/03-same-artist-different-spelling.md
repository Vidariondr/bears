# 03: The Library flags one artist spelled two ways and offers Rename artist to merge them

**What's wrong:** the user's library copy (`test_music/`) has the same artist in two folders,
spelled differently, so Navidrome shows two artists:

```
All-4-One   / All‐4‐One     (second uses U+2010 HYPHEN, not "-")
Anne-Marie  / Anne‐Marie    (same)
Aronchupa   / AronChupa     (case)
Alter       / Alter_        (Picard's "." replacement; Alter_ is a Leftover folder, issue 02)
```

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

**Proposal (from the grilling):** the Library flags artists whose names are equal once case,
Unicode hyphen/dash variants and punctuation are ignored, and offers the existing Rename artist
(GLOSSARY.md) to merge one into the other.

For the brief (docs/agents/issue-tracker.md, near-misses): names that must *not* be flagged as
the same, e.g. `Alan Walker` vs `Alan Walker & Sasha Alex Sloan` (a collaboration, both in the
library), `2WEI` vs `2WEI, Ali Christenhusz & Edda Hayes`, `AronChupa` vs `AronChupa & Little
Sis Nora`.

Found while picking tracks for `.scratch/manual-env-real-music/` (2026-12-21); the manual env
seeds the All-4-One pair for it.
