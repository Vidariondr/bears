# Spec: Library

Status: resolved (implemented)

The route to this spec, and the reasoning behind every decision in it, is the wayfinder map
`docs/specs/library-map.md` and its resolved tickets `.scratch/library/issues/01`–`11`. This spec
states what to build; when a build issue says "see ticket NN", that ticket's `## Answer` is the
source of truth for the detail. Build issues are `.scratch/library/issues/12`–`33`. The
`.scratch/` issue files this spec names left the tree at the cut (launch 17, 2026-12-29);
`git log --all -- <path>` finds each in history.

## Problem Statement

Bears can bring tracks into the library but knows nothing about the library once they are there:

- There is no way to see what is in the music folder: which albums, which tracks, which albums
  are incomplete or spread over several folders.
- Fixing a tag on a library track means a separate tagger, which knows nothing about Navidrome's
  persistent ids, so an innocent retag-and-move silently orphans favorites and playlist entries
  (`docs/navidrome-pid.md`).
- The importer judges whether an Incoming track belongs to an album already in the library by
  folder only. It can't see that a track arriving from a single belongs on an album the user
  already has, or that it fills a gap in that album.
- A bad rip already in the library can only be replaced by hand, and a gap in an album can't be
  turned into a download.
- The `tag_editor` module is an empty stub, and its name describes one feature, not the screen.

## Solution

A **Library** module (the renamed `tag_editor`) on top of a Library that lives in `bears.core`:

- **Bears scans the music folder itself** into its own SQLite tables, incrementally (stat every
  file, re-read tags only on mtime/size change), at startup, hourly and on a Rescan button.
  Albums are grouped like Navidrome's album PID (release id, else album artist + album +
  release comment). It
  never depends on Navidrome for what is in the library.
- **One album table** is the Library screen: search, filter chips with counts, an artist strip,
  albums expanding in place to their tracklist with **Missing tracks** as greyed rows, and a
  track modal with every tag editable.
- **Release links** say which Release an album is: taken from `musicbrainz_albumid` in the
  tags, or linked by hand (MusicBrainz or Deezer), or proposed in bulk by a **Link all
  albums** job and confirmed by the user. A linked Release's tracklist is cached, so Missing
  tracks show offline.
- **Every edit is safe for Navidrome**: the PID check runs on every save and prompts only when
  a PID changes; a retag that changes a file's path moves it only after Navidrome has rescanned
  (**Pending move**); album-wide edits are all-or-nothing with rollback; every edit is recorded
  with **Undo**.
- **Edits**: track tags, album-wide fields, Move to album, cover, Write Release to files,
  **Gather** a **Scattered album**, **Rename artist**.
- **Handoffs**: Send to audio editor (a link; the trim is an undoable Library edit), and
  **Download requests** (Redownload a bad rip, Find download for a Missing track), whose
  arriving files are reviewed in the importer with a **Replacement Candidate** or a pinned
  **Library Candidate**.
- **The importer uses the Library**: Existing album becomes Library-based, and an Incoming track
  whose recording is on a linked album's Release gets a Library Candidate ("Into *Discovery*
  (your Library)") that fills a Missing track or flags a duplicate.

## User Stories

Browsing

1. As a user, I want to see every album in my music folder in one table (cover, album, album artist, year, tracks, Release source, flags), so that I know what Bears thinks my library is.
2. As a user, I want to search albums, artists and track titles from one box, so that I can find anything quickly.
3. As a user, I want filter chips with counts (Has Missing tracks, Scattered, No Release linked, Pending moves, Release proposed), so that I can work through one kind of problem at a time.
4. As a user, I want clicking an artist to filter the table to that artist, matching album artist or track artist, with a strip showing album and track counts, so that I can see an artist's albums and guest appearances.
5. As a user, I want an album to expand in place to its tracklist, so that I never lose my place in the table.
6. As a user with an incomplete album, I want Missing tracks shown as greyed rows in their track-number place, so that I can see exactly what's missing.
7. As a user, I want the track count shown as `12/14` (in the warning color when tracks are missing) for linked albums, so that incomplete albums stand out.
8. As a user, I want albums whose tracks sit in several folders flagged as Scattered, with the folders listed, so that I can tidy them.
9. As a user, I want to preview a track in a small floating player with a volume slider, so that I can check a track without leaving the Library.
10. As a user, I want the first scan of a big library to show its progress (a bar, and a "please wait" until every file is read) in place of an album list that keeps changing under me, and then the whole list at once; Getting tracklists' counts then fill in on the rows I see, without the page reloading, so that the page stays usable on a big library (#40).
11. As a user, I want a Rescan button and a summary of what the last scan found (added, removed, changed, unreadable), so that changes I made with other tools show up when I want.

Release links

12. As a user, I want an album whose files carry a MusicBrainz album id to be linked automatically, so that I don't redo work Picard or the importer already did.
13. As a user, I want to Find Release for an unlinked album, with MusicBrainz and Deezer results ranked by fit and each result's tracklist shown next to my tracks, so that I pick the right edition.
14. As a user, I want to paste a MusicBrainz or Deezer release link instead, so that I can link an album I've already looked up.
15. As a user, I want to Unlink an album, so that I can take back a wrong link.
16. As a user with thousands of albums, I want a Link all albums job that proposes a Release for every unlinked album it is confident about, so that I don't link them one by one.
17. As a user, I want to review the proposals in the album table, confident ones pre-checked, and confirm them with one button, so that nothing is linked without my say.
18. As a user, I want to write a linked Release's ids into the files, warned that the album's star moves, so that Navidrome and other tools see the Release too.

Editing

19. As a user, I want to click a track and edit any tag in a modal, with changed fields marked, so that fixing a tag takes seconds.
20. As a user, I want to be warned in plain words only when an edit changes a Navidrome id (and how: "the album's star moves to the new album"), so that warnings mean something.
21. As a user, I want a retag that changes where a file belongs to move it only after Navidrome has rescanned, shown as a Pending move, so that favorites and playlists survive.
22. As a user, I want editing album fields to apply to every track or none, so that an album is never left half-retagged.
23. As a user, I want to move a track to another album, so that a track filed under a single joins its album.
24. As a user, I want to change an album's cover from the Library, so that I don't need another tool for it.
25. As a user, I want to Gather a Scattered album into its layout folder, previewing every move and blocked on clashes, so that the album ends up in one place safely.
26. As a user, I want to rename an artist everywhere (artist, album artist, "X feat. Y", Separate artists), merging onto an existing spelling, with one preview and one prompt, so that inconsistent spellings get fixed once.
27. As a user, I want Undo on recent edits, refused when the file changed outside Bears since, so that a mistake is cheap and Undo never clobbers someone else's change.

Handoffs

28. As a user, I want Redownload on a bad rip, reviewed in the importer as a Replacement Candidate that keeps the track's tags, so that I replace audio without retagging.
29. As a user, I want Find download on a Missing track (and Find all missing on an album), with the arriving file proposed to fill that exact track, so that gaps become downloads.
30. As a user, I want to see a request's state on the track row (requested, waiting in import, failed with Retry), so that I know where it is.
31. As a user, I want Send to audio editor on a track, undoable, so that I can trim silence off a track in my library.

Importer

32. As a user, I want an Incoming track from a single to be offered "Into *Discovery* (your Library)" when Discovery is linked and has that recording, so that the track joins my album instead of starting a new one.
33. As a user, I want such a Candidate to say whether it fills a Missing track or duplicates a track I already have, so that I don't import the same song twice by accident.
34. As a user, I want the importer's Existing album badge to follow the Library's album grouping, so that it agrees with the Library screen.

Leftover folders

35. As a user, I want the Library's **Leftover folders** section to list the folders in my music folder with no audio left in them (what's in each), and to Delete the ones I tick as one Library edit that Undo in Recent edits puts back, so that moved albums don't leave clutter behind.
36. As a user with a folder that must never be deleted (a sync tool's folder), I want to **Dismiss** it, from its row or for every ticked folder at once, so that it leaves the list with everything under it and is never offered for Delete (#48). The server refuses a Delete naming a Dismissed folder, a folder under one, or a folder holding one, since the list may be stale in another tab. A folder holding a Dismissed one is never listed whole: its other Leftover folders are listed on their own. Only a folder on the list can be dismissed: the server refuses one that is gone, has audio, or is no longer listed.
37. As a user, I want a "Dismissed folders (N)" line at the end of the section that opens the list of Dismissed folders, each with **Bring back**, so that I can undo a Dismiss: a folder brought back is listed again if it's still a Leftover folder. The section shows while there are Leftover folders or Dismissed folders (#48).

Dismiss and Bring back change no files, so they aren't Library edits and have no Undo in Recent edits. Dismissed folders are stored by path, relative to the music folder, in the library module's own table (`library_dismissed_folders`), and survive a restart and a scan; files or empty folders arriving in one don't bring it back, and neither does audio arriving and leaving. One that is gone (deleted or renamed outside Bears, or tidied away by a Library edit, which deletes the folders it empties, Dismissed or not) is forgotten the next time the list is read: a folder made later at that path isn't dismissed.

## Implementation Decisions

Settled while charting (map Notes):

- `modules/tag_editor` becomes `modules/library` (`BEARS_MODULE_LIBRARY_ENABLED`, `/api/library`,
  route `/library`, nav "Library").
- The Library's knowledge (tracks, albums, Release links, cached tracklists, edit history,
  Download requests, Library scan state) lives in `bears.core` so the importer can read it. The
  screen and the edit actions are the `library` module. The module boundary rule is unchanged:
  the importer reads the core tables, never the library module.
- Albums are grouped like Navidrome's album PID: `musicbrainz_albumid` when present, else album
  artist + album + release comment (`albumversion`; a track without a comment keeps the plain
  key, #24). An album's comment shows, muted and in brackets, after its name: **Black**
  (Streaming release). Folders never define an album; a Scattered album is a flag.
- Scale: tens of thousands of tracks. Scans are incremental; nothing loads the whole library
  into memory per request; the album table pages or virtualises.
- Every tag write or move goes through `bears.core.tags.pid_impact` /
  `bears.core.pid.check_pid_impact` (CLAUDE.md, Navidrome PID rule).

Decisions by area, each detailed in its ticket:

| Area | Ticket | Build issues |
|---|---|---|
| Library scan, outside changes | 10 | 13, 14, 15 |
| Screens, preview player | 06 | 15, 16, 20 |
| Release link storage, tracklists | 01, 02 | 17, 18, 24 |
| Edit safety, Undo | 04 | 19, 20, 21, 22, 25, 26 |
| Gather | 08 | 25 |
| Rename artist | 09 | 26 |
| Incoming fit, Library Candidate | 03 | 27, 28, 29 |
| Trimming, Redownload | 05 | 30, 31, 32 |
| Find download for a Missing track | 07 | 30, 31 |
| Link all albums | 11 | 33 |

Build order (each issue leaves the app working; `Blocked by` lines in each issue are binding):

1. **Foundation**: 12 rename → 13 core Library tables + scan → 14 Accept registers its track.
2. **Read-only Library**: 15 album table → 16 preview player → 17 Release links + Missing tracks
   → 18 Link Release by hand.
3. **Edits**: 19 edit engine → 20 track modal → 21 Move to album, 22 Edit album, 23 Change
   cover, 24 Write Release to files, 25 Gather, 26 Rename artist.
4. **Importer**: 27 stable Candidate ids → 28 Library-based Existing album → 29 Library
   Candidate.
5. **Handoffs**: 30 Download requests → 31 importer side of requested files; 32 Send to audio
   editor.
6. **Bulk**: 33 Link all albums.

Core pieces several issues share, and the issue that builds each:

- `bears.core.library` (13): the tables, the scan, album grouping, Scattered detection, the
  "register a track Bears just wrote" entry point (used by 14 and every edit).
- Job queue progress / cancel / resume after restart (13; reused by 33).
- `bears.core.library_edits` (19): the edit runner. Takes a set of per-file changes (tags and/or
  path), runs the PID verdicts, saves the "before", applies all-or-nothing with rollback,
  schedules Pending moves behind a Navidrome scan, records one Undo entry. Every edit issue
  (20–26, 31, 32) calls it rather than writing files itself.
- `NavidromeClient.get_scan_status` (19).
- The release-tracklist clients: MusicBrainz `release/<MBID>?inc=recordings+isrcs+media` and
  Deezer `album/<id>/tracks?limit=200` (17), and the track-fits-Release matcher (17, reused by
  29, 31, 33).
- The shared floating player and the cover components move from `frontend/src/modules/importer/`
  to `frontend/src/shared/` (16, 23).

## Testing Decisions

- Test behaviour at the HTTP seam with real audio fixture files in a temp music folder, as the
  importer's suites do; outbound HTTP faked by `tests/http_wire.py`. No tests of private helpers.
- The scan: added / removed / retagged / moved-outside files, mtime+size skip, outside-move
  pairing, unreadable files, a concurrent edit skipped.
- The edit runner: rollback after a failure mid-album (simulate a write failure on the Nth file),
  Pending move held until the fake Navidrome reports the scan done, Pending move dropped when the
  file changed, Undo refused when the file changed.
- PID verdicts are asserted from what the API returns (warning text comes from the backend, not
  duplicated in frontend tests; see `docs/agents/issue-tracker.md`).
- The smoke check gains the Library page (renamed from `tag-editor`) and keeps failing on a
  second audio player.
- Album-wide edits, Write Release to files and Rename artist are each tested by hand against a
  real Navidrome (its ids, PIDs and stars before and after), confirming where the album's star
  lands.

## Out of Scope

- Building the audio editor and the downloader (only their handoff contracts are here). Until
  the downloader registers a `download.request` handler, issue 30's buttons stay hidden; tests
  register a fake handler and write arrivals by hand.
- Playback beyond previewing a track.
- Rethinking the module architecture.
- Album gain.
- Moving an album that sits whole but off its layout path, or re-laying out the library after a
  template change.
- Trimming Incoming tracks.
- A file watcher on the music folder.
- iTunes Release links.

## Further Notes

- Glossary terms used throughout: Library, Missing track, Release link, Proposed Release,
  Library scan, Pending move, Scattered album, Gather, Rename artist, Undo, Redownload, Download
  request, Library Candidate, Replacement Candidate (`GLOSSARY.md`).
- The screen prototype is on branch `prototype/library-screens` (`/tag-editor?variant=D` in
  `pnpm dev`); it is a reference for layout, not code to merge.
- `.scratch/importer-backlog/issues/33-musicbrainz-lookup-misses-releases-past-25.md` (25-Release
  cap on recording lookups) affects how many Releases an identified track sees, and so how often
  issue 29 finds a fit by recording id; it is not a blocker.
