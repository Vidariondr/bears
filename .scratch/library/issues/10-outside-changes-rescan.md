Type: grilling
Status: resolved

# Notice changes made outside Bears to the music folder

## Question

How does the Library find out about files added, removed, retagged or moved in the music folder
by something other than Bears (another tagger, a manual copy, Navidrome-side tools)? Which
triggers: a file watcher (like the importer's on the import folder), a periodic scan, a "Rescan"
button, or a mix? What makes a scan incremental at tens of thousands of tracks (mtime + size,
folder mtimes)? How does an outside change meet Bears' own state: a Pending move whose file
vanished or was edited, an Undo record whose "before" no longer matches the file, a Release
link on an album whose tags now name a different release? And what does the first scan of a
library look like (progress, partial results while it runs)?

## Answer

Resolved 2026-12-18 (grilling with the user).

1. **Triggers: periodic scan + button, no watcher.** An incremental Library scan runs at startup
   and every hour (`BEARS_LIBRARY_SCAN_INTERVAL`, `0` = off), plus a "Rescan" button on the
   Library screen with "Full rescan" as a secondary choice (re-reads every file's tags
   regardless). No inotify: unreliable on NAS/SMB/NFS and bind mounts, and watch limits at tens
   of thousands of folders.
2. **Incremental = stat every file.** Folder mtimes miss in-place retags, so every file is
   stat'ed; tags are re-read only when mtime or size differs from the database.
3. **Outside moves keep the track's identity** when one scan sees a file vanish and a new one
   appear with the same size and the same audio tags (Undo history, Download requests, Pending
   move stay attached). Otherwise it is a removal plus an addition; no pairing across scans.
4. **Pending move**: just before moving, the file is re-checked against the tags Bears wrote; if
   it is gone or its tags differ, the move is dropped and shown in the edit history as "not
   moved: changed outside Bears".
5. **Undo**: refused when the file no longer matches the edit's "after" ("changed outside Bears
   since this edit"); the record stays as history only.
6. **Bears' own writes** (Library edits and Accept) record the file's new mtime and size in the
   same step, so a scan never mistakes them for outside changes. Accept registers the track in
   the core Library tables immediately (no waiting for a scan; module boundary kept).
7. **First scan** is a job: a progress banner ("Reading your library: 12,340 / 30,112 files"),
   albums appear as read, browsing and preview work, but every edit and Gather is disabled until
   it finishes. Later incremental scans don't block edits.
8. **Tracklists are fetched lazily**: a Release named by tags with no cached tracklist is fetched
   when the album is first expanded, then cached; an outside change of release id clears the
   cache. The album table shows a Missing-track count only for albums with a cached tracklist
   (blank, not "0 missing", otherwise).
9. **A database-only Release link follows an outside album rename** when every track of the old
   album now forms exactly one new album; dropped on split or merge.
10. **Removed outside**: the track is deleted with its Undo records; its open Redownload request
    is cancelled (an already-arrived file loses its Replacement Candidate and is reviewed
    normally); an empty album disappears with its database-only link and cached tracklist. No
    tombstones.
11. **Concurrency**: a scan skips files with an edit in flight or a Pending move; one scan at a
    time (Rescan during a scan is a no-op, button shows "Scanning…").
12. **Surfacing**: only a summary next to Rescan ("Last scanned 14:02 · 3 added, 1 removed, 2
    changed, 1 unreadable", unreadable expands to paths). No change feed. Non-audio files are
    ignored by extension; unreadable audio files stay out of the Library and are listed only there.
