# 04: The layout template can't express the library's Disc folders and release comments

**What's wrong:** besides the characters in issue 01, two more of the user's Picard naming rules
can't be written as a Bears layout template, so a Library edit to those tracks moves them
(`backend/bears/core/library_edits/engine.py:310-332`):

- **`Disc N` subfolders** for multi-disc albums only:
  `2Pac/Greatest Hits/Disc 2/17 - Changes feat. Talent.mp3` renders as
  `2Pac/Greatest Hits/17 - …`. The template has `{disc}` but no "only when the album has more
  than one disc".
- **The release's disambiguation comment in the album folder:**
  `8 Graves/Black (Streaming release)/` renders as `8 Graves/Black/`, and
  `Arcane/Arcane League of Legends (Soundtrack from the Animated Series) (Exclusive Version; Pink
  Splatter Vinyl Variant)/` as `…(Soundtrack from the Animated Series)/`, which two editions of
  one album would then share.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

Found while picking tracks for `.scratch/manual-env-real-music/` (2026-12-21), rendering every
track in `test_music/` with the default template: 32 of 203 differ from where the file is; 18
are issue 01, 4 are `Disc N`, 6 are release comments. The other 4 are the files' own quirks (a
track tag 09 in a `01 - ` file, a missing track number, Akon's stray `Akon feat. …` file name,
album artist `Aronchupa` in folder `AronChupa`: issue 03).

Not raised in the grilling (found while writing issue 01): triage decides whether it's wanted.
