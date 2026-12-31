# Spec: Incoming albums — review and Accept several Incoming tracks as one album

Status: resolved (implemented, merged 2026-12-26, manual-tested 2026-12-26; tickets in
`.scratch/album-review/issues/`, in git history since the cut)

## Problem Statement

Every Incoming track is reviewed and Accepted on its own. An album dropped into the import folder
as a folder means a dozen Accepts, each with its own Candidate list, and nothing keeps them on
the same Release. When they disagree (track 7 picked from another edition, a compilation),
the fix comes after Accept, in the Library: Find Release, then Write Release to files. That
second pass retags files Navidrome has already seen: each retag needs a PID check, may become a
Pending move, and the tracks can sit in two album folders meanwhile. Avoiding exactly that is
the importer's job.

## Solution

An **Incoming album** (GLOSSARY.md): several Incoming tracks reviewed and accepted together.
The files that arrive in one folder of the import folder become one automatically; the user
can also put Incoming tracks together by hand, take one out, or break one up. The Incoming
album offers **album Candidates** (one per Release, ranked by how many of its files it holds),
shows the chosen Release's tracklist with each file placed on its track, takes small edits
(**Edit tags**) or a full hand-tagging (**Tag by hand**), and **Accept album** puts every file
into the library in one go: one Release, one cover, one album folder. A batch can still mix
albums and single tracks; there is no global album mode.

Came from importer-backlog 02 (parked until the downloader was designed). The downloader turned
out to hand over one track per Download request, never an album, so groups come from folders
the user drops in and from tracks grouped by hand (a pasted YouTube playlist arrives as loose
files: downloader-backlog 03).

## Decisions (grilled 2026-12-25)

- **Worth building** over "Accept one by one, then fix in the Library": the second pass is the
  PID risk the importer exists to avoid.
- **Where an Incoming album comes from: both ways.**
  - **By folder:** the audio files directly in one subfolder of the import folder become one
    Incoming album when there are at least 2 (a lone file in a folder stays a single Incoming
    track). Disc subfolders under one parent (`CD1`/`CD 2`/`Disc 1`/`Disc 2`… by folder name,
    or sibling folders that each hold one different disc number by disc tag, the Library's
    Scattered rule in `bears.core.library.grouping`) make one Incoming album. Files directly in
    the import folder itself (where the downloader puts everything) are never grouped. An album
    still being copied grows: each file joins its folder's Incoming album as the watcher
    notices it.
  - **By hand:** tick two or more single Incoming tracks in the list, then **Review as an
    album**. A member can be taken out (**Take out of album**, it becomes a single Incoming
    track again); **Break up** dissolves the Incoming album. An Incoming album left with one
    member dissolves on its own.
  - **Requested files never join** (a Redownload's Replacement Candidate and a Missing track's
    pinned Candidate already say where they go): their tick box is disabled. They land in the
    import folder's root, so they're never grouped by folder either.
- **Matching.** Each member is still matched on its own, as today (AcoustID → MusicBrainz, then
  text search). The Incoming album then offers **album Candidates**, one per Release:
  1. Releases its members' own Candidates name, ranked by how many members they hold ("11 of
     12 files"), then earliest date;
  2. a MusicBrainz + Deezer search for the members' mostly shared album artist + album (the
     Library's Find Release search, `bears.modules.library.release_search`, moves into
     `bears.core` so both modules use it; module boundary rule);
  3. the Library: "Into *Doolittle* (your Library)" when the files fit an Existing album
     (linked albums by their cached tracklists, as Library Candidates do today).
  The top one is chosen. A manual search box searches for another Release. Choosing one fetches
  its tracklist (`bears.core.library.releases.fetch_tracklist`) and places each file on a track
  by the Library's rules (`bears.core.library.matching.match_tracks`: release track id,
  recording id, ISRC, then title + length within 3 s).
- **Files and tracks that don't line up:** a Release track with no file is greyed and marked
  **Missing** (after Accept it's simply a Missing track of the new album; it never blocks). A
  file on no track goes under **Not on this Release**: the user picks its track from a list,
  takes it out, or Rejects it. Two files on one track are both flagged, and one must move.
- **Accept album** accepts every member at once, and only when every file sits on a track, no
  track has two files, and no member is still matching. There's no partial Accept: to leave a
  file out, take it out or Reject it first. Each file gets the Release's album-wide tags plus
  its own track's title, artist, Separate artists, disc and number.
- **It runs as a background job** with progress in the panel ("Adding 5 of 14…"). It can't be
  all-or-nothing on disk: a file moved into the library stays there. If file 9 fails (disk
  full), files 1–8 stay accepted, 9–14 stay in the Incoming album with the error and **Try
  again** (which resumes with file 9), and Recently handled says "Accepted *Doolittle*, 8 of 14
  tracks". The checks before Accept (placement, clashes, the library check) catch everything
  that can be caught before a file moves.
- **The library check** (`library-target` today) runs once for all members before Accept album:
  every file whose library path already holds a track is listed with its PID verdict, and
  **Accept album** becomes **Replace anyway** for all of them. Joining an Existing album flags,
  per row, a track number already taken.
- **Edit tags** keeps the chosen Release and changes a few of its tags: the album-wide fields
  (Album, Album artist, Year, Genre, **Separate album artists**) and, per track, **Title**,
  **Artist** and **Separate artists**. The edits lie over the Release's tags; its MusicBrainz
  ids (album id, recording and release track ids) stay, as single-track Edit manually does
  today (`tags_override` over the Candidate). Changed fields are outlined, the header counts
  them ("2 tags edited"), **Undo my changes** drops them. Choosing another Release while there
  are edits first asks "Drop your 2 edits?".
- **Separate artists of an edited track:** an edited Artist drops the Release's list (it no
  longer describes it), so Navidrome's split rules apply, unless the user fills **Separate
  artists** (names separated by ";", empty = Navidrome splits it), as in single-track Edit
  manually.
- **Tag by hand** (no Release fits: a YouTube Music album with odd titles, a bootleg): one form
  for the album-wide fields (Album, Album artist, Year, Genre), and one row per file with track
  number, Title, Artist and Separate artists, prefilled from the file's own tags and its best
  Candidate. Track numbers default to the files' order (track tag, else file name); disc
  numbers come from the disc subfolder when there is one.
- **One cover for every member**, by the Cover art mode as today. Default, the first that
  exists: a Chosen cover the user picked; a cover image in the dropped folder itself
  (`cover.*`, `folder.*`, `front.*`); the chosen album Candidate's cover; the first member's
  Embedded cover. Change cover is today's modal, with the dropped folder's image as one more
  tile.
- **After Accept album, the dropped folder is deleted** once it holds no audio (its `cover.jpg`,
  `.cue`, `.log`, `.nfo`, `.m3u` go with it). A folder still holding audio (a member taken out
  and still waiting) stays.
- **No album ReplayGain:** track gain per file as today. Album gain would go stale the moment
  a Missing track is filled or the album joins an Existing album.
- **Reject album** Rejects every member. **Recently handled** shows the Incoming album as one
  entry ("Accepted *Doolittle*, 12 tracks"); **Undo** on a Reject brings the whole Incoming
  album back.
- **While members are matching, and when members change:** album Candidates are recomputed when
  a member finishes matching, joins or leaves. While some still match, the panel shows
  "Matching 8 of 12 files" and Accept album waits. A member whose matching failed stays in,
  with its error and **Retry**, and can still be placed on a track by hand.
- **Single tracks get the same look** (their own ticket): the player in the band, cover captions
  without the source, the Existing album as a numbered tracklist with the free slot marked, and
  **Edit manually** renamed **Edit tags**.

## Layout (prototyped 2026-12-25)

Variant D ("Folders list + A panels") of the prototype on branch `prototype/incoming-album`
(commit `6b9273b`; files under
`frontend/src/modules/importer/prototype-album/`: `VariantD.tsx` wires `VariantC.tsx`'s list to
`VariantA.tsx`'s `Panel` and `SingleTrackA.tsx`; run `pnpm dev` on that branch and open
`/importer?variant=D`). The user tried A ("Tree + panel"), B ("Album workspace": full-width,
one row per file with a track picker) and C ("Folders + side by side": Release cover cards
across the top, "Your files" | "On the Release" columns), liked A's panel and C's list, and
asked for D. Fold it in by rewriting it, not by copying the prototype code (all its data is
faked in memory).

- **The list is split by folder.** Each Incoming album is a box: a heading row (album name,
  folder path, or "grouped by hand") that opens the album panel, and its members always listed
  under it (clicking one opens the panel with that member shown inline). The single Incoming
  tracks sit in a box headed **Single tracks**, each with the tick box for grouping by hand;
  ticking shows a bar "N picked · **Review as an album**".
- **The album panel (A):** a band with the cover (caption: resolution and what Accept does,
  "1000×1000 · will embed", never the source) and Change cover, the album name, the album artist,
  "14 files from `<folder>/`", **Accept album**, **Reject album**, **Break up**, and what holds
  Accept back ("1 file not on a track"). Below, two columns: **Release** (album Candidate rows:
  cover, album, year · type · country · track count · source, "13 of 14 files"; then **Tag by
  hand**; then the search box) and **Tracks · 13 of 15 with a file** with **Edit tags** beside
  the heading: one row per Release track (number, title, the track's artist credit when it isn't
  the album artist, length), its file under it ("↳ 01 - Debaser.flac", length), Missing for none,
  then a **Not on this Release** box. Clicking a file opens, inline, its track picker and its
  detail: path, format, length, a player, "In the file | Will be" for title / artist / album /
  track, **Take out of album**, **Reject**.
- **Artist credits are written once, with each artist highlighted inside them:** "[Kavinsky] &
  [Lovefoxxx]" is two artists in Navidrome, "[Kavinsky & Lovefoxxx]" one. The names are the
  source's Separate artists list, else the credit cut by Navidrome's split rules
  (`BEARS_NAVIDROME_ARTIST_SPLIT`); the tooltip spells it out ("2 artists in Navidrome:
  Kavinsky, Lovefoxxx"). One style for both (the user found dashed vs solid pills unclear) and
  no second copy of the names.
- **Edit tags:** the album fields become a form (Album, Album artist, Year, Genre, Separate
  album artists); each track row gets inputs labelled **Title**, **Artist** and **Separate
  artists** (aligned), with the highlighted credit under them updating as the user types.
  **Undo my changes** and **Done** replace Edit tags while editing.
- **The single-track panel (A, close to today's):** a band with the cover, caption and Change
  cover, the title, artist · format · length, **Accept**, **Reject**, **Edit tags**, and the
  player; then **Candidates** as rows (title, artist, album · year · type · track; source and
  confidence on the right; the Adds to… / Replaces… badge on the row) with the search box, and
  **Tags** ("In the file | Will be", changed values bold, a blank one "· kept"), then the
  Existing album as a numbered tracklist with this track's slot marked ("5. Levitating would go
  here").

## Out of scope

Album ReplayGain; a partial Accept album (leaving files out without taking them out first);
fuzzy grouping of loose files into albums by their tags (only folders and by hand); grouping
requested files; Discogs as a Release source (`.out-of-scope/discogs-metadata.md`); uploading files from the
browser (importer-backlog 43); reading `.cue` sheets; moving files between Incoming albums
other than take out and group again.

## Testing

- Backend: grouping by folder (subfolder of ≥2 files, lone file, root files never, disc
  subfolders by name and by disc tag, a folder still being copied) as unit tests on the
  grouping function. Album Candidates and placement at the HTTP seam with faked Candidate
  sources and `tests/http_wire.py` fixtures for the moved Release search. Accept album as a
  job: every member accepted with the Release's tags; a failure part-way leaves the rest in
  the Incoming album and Try again resumes; the dropped folder deleted only once it holds no
  audio. The PID check runs before any file moves (Navidrome PID rule).
- Placement near-misses next to the matches: "Hey (Live at the BBC)" 27 s longer than "Hey"
  must not place; "Vol. 1" vs "Vol. 2"; a compilation holding 6 of 14 ranks below the album
  holding 13 of 14. Run the ranking against real folders from `test_music/` (ask the user for
  a few real albums, `user-offers-real-music-for-testing`) and quote hits and misses in the
  tickets (`docs/matching.md`).
- Smoke check: an Incoming album in the smoke server's import folder; open it, place a file by
  hand, Accept album, and Recently handled; one audio player.
- Frontend unit tests only for pure logic (the highlighted credit's parts, "N of M files",
  the Separate artists text ↔ list).
