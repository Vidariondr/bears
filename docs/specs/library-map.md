# Map: Library

Label: wayfinder:map

## Destination

**Reached 2026-12-18**: spec `docs/specs/library.md`, build issues
`.scratch/library/issues/12`–`33` (all `ready-for-agent`).

The `.scratch/` issue files this map names left the tree at the cut (launch 17, 2026-12-29);
`git log --all -- <path>` finds each in history.

A spec for the **Library** module, split into `ready-for-agent` issues. It covers browsing
artists, albums and tracks; the album view with Missing tracks; editing (tags, Separate artists,
cover art, moving to another album); the handoff contracts for trimming and redownload; and the
importer using the Library to show which album an Incoming track fits.

## Notes

- Domain: `GLOSSARY.md` (Library, Missing track, Release, Existing album, Separate artists).
  Every session: call the Skill tool for "grilling" and "domain-modeling" on grilling tickets.
- Settled while charting:
  - `modules/tag_editor` becomes `modules/library` (`BEARS_MODULE_LIBRARY_ENABLED`,
    `/api/library`, nav "Library"); the rename is one of the first build issues.
  - The Library's knowledge (albums, tracks, Release links) lives in `bears.core` so the
    importer can read it; the screen and editing are the `library` module. Module boundary
    rule is kept as is.
  - Bears scans the music folder itself (via `core.tags`) into its own SQLite tables; it never
    depends on Navidrome. Its own edits update the tables immediately.
  - Albums are grouped by tags like Navidrome's album PID (release id, else album artist +
    album), not by folder. An album spread over several folders is flagged ("scattered").
  - Assume tens of thousands of tracks: scans must be incremental, not full-on-startup.
  - Preview playback only, sharing the one app audio player.
- Every tag write or move goes through `bears.core.pid.check_pid_impact`
  (`docs/navidrome-pid.md`). Writing a release id onto an album changes its album PID.

## Decisions so far

- Which Candidate sources return a Release's full tracklist (`.scratch/library/issues/01-release-tracklist-sources.md`):
  MusicBrainz does tracklists and track-to-every-Release; Deezer and iTunes give tracklists but
  map a track to one album only; iTunes has no ISRCs.

- Edit safety in the Library (`.scratch/library/issues/04-edit-safety.md`): path-changing edits retag, wait for a
  Navidrome scan, then move; album-wide edits all-or-nothing with rollback; prompt only when the
  PID changes; every edit recorded with Undo.

- Where an album's Release link is stored (`.scratch/library/issues/02-release-link-storage.md`): in Bears' DB,
  taken from `musicbrainz_albumid` when the files have it (tags win); linked by hand on demand
  (MusicBrainz/Deezer), never in the background; "Write Release to files" is a separate edit.

- When an Incoming track fits an album (`.scratch/library/issues/03-incoming-fit.md`): Existing album becomes
  Library-based (PID grouping); a recording on a linked album's Release adds a Library
  Candidate (fills a Missing track, or a duplicate) sorted on top, album fields copied from the
  album's files; needs stable Candidate ids first.

- Handoff contracts for trimming and redownload (`.scratch/library/issues/05-handoff-contracts.md`): trimming is
  a link to the audio editor, in place, undoable; Redownload is a `download.request` job plus a
  core requests table, and the file is reviewed in the importer as a Replacement Candidate that
  keeps the track's tags.

- Library screens (`.scratch/library/issues/06-library-screens.md`): one filterable album table (artist is a
  filter, album expands in place with Missing tracks as greyed rows); a track opens a modal with
  editable tags; the preview player is a small floating window with volume.

- Find download for a Missing track (`.scratch/library/issues/07-find-download-missing-track.md`): the same
  `download.request` job and core table (now Download requests: a track or a Missing track);
  the file gets a pinned Library Candidate filling that track; "Find all missing" makes one
  request per track.

- Gather a scattered album into one folder (`.scratch/library/issues/08-gather-scattered-album.md`): Scattered
  means not sharing one album folder (disc subfolders count as one), never judged by the
  template; Gather moves every track to its full layout path, no retag, blocked on clashes,
  all-or-nothing with one Undo, sidecars follow, only empty folders deleted.

- Rename an artist across the Library (`.scratch/library/issues/09-rename-artist.md`): whole-name matches (Navidrome's
  split rules) in artist, album artist and Separate artists, Library-wide; renaming onto an
  existing name merges; all-or-nothing, one prompt (artist star always lost), one Undo, two-step
  moves; the artist filter also matches track artists.

- Notice changes made outside Bears to the music folder (`.scratch/library/issues/10-outside-changes-rescan.md`):
  hourly incremental scan + Rescan button, no watcher; stat every file, re-read tags on
  mtime/size change; Bears' writes and Accept update the tables at once; outside changes drop
  Pending moves and refuse Undo; first scan blocks edits; tracklists fetched when an album opens.

- Link all albums in one job (`.scratch/library/issues/11-link-all-albums.md`): a user-started job proposes
  Releases for unlinked albums (files must fit at their positions, fewest tracks wins, identical
  editions collapse; MusicBrainz then Deezer); the user confirms them in bulk from a "Release
  proposed" table filter; no Undo, Unlink instead; stale proposals are dropped.

## Not yet specified

## Out of scope

- Building the audio editor and downloader themselves (only their handoff contracts are here).
- Playback beyond previewing a track: listening is Navidrome's job.
- Rethinking the module architecture.
- Album gain.
- Moving a whole-but-misplaced album to its layout path, or re-laying out the library after a
  template change (Gather a scattered album into one folder (`.scratch/library/issues/08-gather-scattered-album.md`)):
  same mechanism as Gather, a possible later effort.
- Trimming Incoming tracks (Handoff contracts for trimming and redownload (`.scratch/library/issues/05-handoff-contracts.md`)):
  the Library only hands off its own tracks; an Incoming track can be Rejected and redownloaded.
