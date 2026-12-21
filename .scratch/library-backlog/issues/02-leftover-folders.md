# 02: The Library lists Leftover folders and offers to delete them

**What's wrong:** 30 of the album folders in the user's library copy (`test_music/`) have no
audio under them, only files left behind: a `cover.jpg` (sometimes also `cover.2.jpg`, or an
empty `Disc 2/`). Most sit next to the folder their tracks now live in, from an earlier retag:

```
Bajm/Plomien Z Nieba/            (cover.jpg)  next to  Bajm/Płomień z nieba/
Alex Warren/You'll Be Alright, Kid (opaque white vinyl)/   next to  …/You’ll Be Alright, Kid (opaque white vinyl)/
Backstreet Boys/The Hits - Chapter One/        next to  Backstreet Boys/The Hits_ Chapter One/
AC_DC/AC_DC/                     (cover.jpg, cover.2.jpg, Disc 2/ with no audio)
Alter_/Dancing with the Devil/   next to  Alter/Dancing with the Devil/
```

Bears never cleans these: `prune` (`backend/bears/core/library_edits/moves.py:101`) only deletes
folders that are completely empty. Navidrome ignores them, but they clutter the music folder and
are what makes a later layout render land in a stale folder.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

**Proposal (from the grilling):** the Library lists every Leftover folder (GLOSSARY.md) with
what's in it and offers to delete them. No track is touched, so no Navidrome PID is at stake.
Open question for triage: whether Bears' own moves should also take a lone cover along when the
last track leaves (Gather and Move to album carry companions already: `Edit.carry_companions`).

Found while picking tracks for `.scratch/manual-env-real-music/` (2026-12-21); the manual env
seeds `Bajm/Plomien Z Nieba/` as a Leftover folder for it.
