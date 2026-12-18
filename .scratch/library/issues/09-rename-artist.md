Type: grilling
Status: resolved

# Rename an artist across the Library

## Question

Is "Rename artist…" (on the artist strip of the album table) wanted, and what does it change:
album artist, track artist, and Separate-artist entries in every album? Every affected album's
PID changes, so how is that warned about (one prompt or one per album), and does it run
all-or-nothing across albums or per album, with Undo? Does it also cover merging two spellings
("Daft Punk" / "Daft punk")?

## Answer

Resolved 2026-12-18 (grilling with the user). Term: **Rename artist** (`GLOSSARY.md`).

1. **Wanted.** "Rename artist…" lives on the artist strip of the album table.
2. **What it changes, Library-wide**: every artist and album artist string, split by Navidrome's
   rules (`navidrome_artist_split`), where a part equals the old name exactly (case-sensitive,
   whole name, so "Rush" never touches "Rushmore"; "X feat. Old" becomes "X feat. New"), and
   every Separate-artists / Separate-album-artists entry equal to it. Guest appearances on
   other artists' albums are included.
3. **Merging spellings is the same action**: renaming onto a name that already exists merges
   the two, and the preview says so ("merges with *Daft Punk* (3 albums)"). One spelling at a
   time. Bears doesn't suggest look-alike spellings.
4. **All-or-nothing across the whole rename**, like album-wide edits and Gather: old tags are
   saved first, and any failure rolls back. One Undo entry, one Navidrome scan.
5. **One preview, one prompt.** The preview lists every changed string, old → new, grouped by
   album. The prompt always says the artist's own star in Navidrome is lost (an artist id is a
   hash of its name). It also gives how many albums get a new id and have their star move (not
   those whose `musicbrainz_albumid` keeps the PID) and how many tracks will move.
6. **Moves follow Edit safety**: all retags, one scan, then the moves. Moved tracks show as
   Pending moves until they land. The rename is disabled while any affected track has a
   Pending move, and blocked on clashes at target paths (listed, never overwritten), as Gather
   is.
7. **Featured-only artists are reachable**: the artist filter (and so the strip and Rename)
   matches album artist **or** track artist. This amends point 2 of **Library screens**
   (`06-library-screens.md`).
8. **MusicBrainz artist ids are left alone**: the rename changes names only.
