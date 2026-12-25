# 07: Single Incoming tracks get the album panel's look

**What to build:** the single-track review moves to the album panel's layout so both read alike.
Nothing about matching or Accept changes. Spec: `.scratch/album-review/spec.md` (Decisions
"Single tracks get the same look"; Layout "The single-track panel"). Layout: the prototype's
`SingleTrackA.tsx` (branch `prototype/incoming-album`, commit `6b9273b`, `/importer?variant=D`, click Levitating);
rewrite, don't copy.

**Blocked by:** 02

It reuses 02's highlighted artist credit and panel pieces.

**Status:** resolved (implemented 2026-12-25; manual check pending)

- [x] The band holds the cover with its caption and Change cover, the title, artist · format ·
      length, **Accept**, **Reject**, **Edit tags**, and the player.
- [x] Cover captions drop the source: "1200×1200 · will embed", "1000×1000 · kept" (today:
      "From iTunes · 1200×1200 · will embed"); the rest of the caption rules stay.
- [x] **Edit manually** is renamed **Edit tags** (same form, same behaviour);
      `scripts/check-glossary-copy` and the smoke check follow the new label.
- [x] The Existing album shows as a numbered tracklist with the slot this track would fill
      marked ("5. Levitating would go here"), and a taken number flagged as today.
- [x] Candidates stay rows (title, artist, album · year · type · track, source and confidence,
      the Adds to… / Replaces… badge) with the search box; Tags stays "In the file | Will be".
- [x] Artist credits in the Candidate rows and Tags use 02's highlighted credit.
- [x] `docs/importer.md`'s Review UI and Cover art sections follow; the manual test cases that
      name Edit manually or a caption follow too.
- [x] The full pre-commit hook passes.
