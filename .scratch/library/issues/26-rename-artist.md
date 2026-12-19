# 26: Rename an artist across the Library

**What to build:** "Rename artist…" on the artist strip: every whole-name credit of the artist
(artist, album artist, "X feat. Old", Separate artists) is renamed Library-wide, merging onto an
existing name, with one preview, one prompt and one Undo.

**Blocked by:** 22 (Edit album)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: story 26. Decision: ticket 09 (every point; term **Rename artist**).

## Agent Brief

**Summary:** A Library-wide multi-album edit through the engine.

**Current behavior:** Navidrome's split rules are mirrored in `settings.navidrome_artist_split`
(default `[" / ", " feat. ", " feat ", " ft. ", " ft ", "; "]`, "Matched ignoring case").
`frontend/src/modules/importer/artistSplit.ts` splits in the frontend for the review page.

**Desired behavior** (ticket 09):
- Matching: split every artist and album artist string by the split rules (separators matched
  ignoring case); a part matches when it equals the old name exactly (case-sensitive, whole name:
  "Rush" never touches "Rushmore"). The part is replaced, separators kept ("X feat. Old" → "X
  feat. New"). Every Separate artists / Separate album artists entry equal to the old name is
  replaced. Guest appearances on other artists' albums are included.
- Renaming onto an existing name merges; the preview says "merges with *Daft Punk* (3 albums)".
- Preview: every changed string old → new, grouped by album. Prompt always says the artist's own
  star in Navidrome is lost (its id is a hash of the name), plus how many albums get a new id and
  have their star move (those without a `musicbrainz_albumid`) and how many tracks will move.
- All-or-nothing across the whole rename, one Undo entry, retags then one scan then moves (Pending
  moves). Disabled while any affected track has a Pending move; blocked on clashes (listed).
- MusicBrainz artist ids untouched.

**Acceptance criteria:**
- [ ] HTTP-seam tests: "Rush" renamed doesn't touch "Rushmore"; "X feat. Old" becomes "X feat.
      New"; Separate artists entry renamed; renaming onto an existing name reports the merge;
      Undo restores every file
- [ ] Manual test step: favourite the artist and star one of its albums in Navidrome, rename,
      rescan, record what survived (`scripts/manual-env navidrome`). Expected: artist star gone,
      album star on the new album id
- [ ] The full pre-commit hook passes

**Out of scope:** suggesting look-alike spellings.
