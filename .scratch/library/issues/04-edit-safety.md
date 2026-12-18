Type: grilling
Status: resolved

# Edit safety in the Library

## Question

How does each edit (tag edit, Separate artists, cover, move to another album) run the PID check and surface it? Must album-wide edits be all-or-nothing so an album is never left half-retagged? How does retag-or-move-not-both sequencing look to the user?

## Answer

Resolved 2026-12-18 (grilling with the user).

1. **A tag edit that changes the file's path also moves it, in two steps.** The layout template
   renders the path from tags, so editing title/album/etc. can change where the file belongs.
   Bears retags now, then moves once Navidrome has rescanned (never both before a scan: the
   retag + move landmine in `docs/navidrome-pid.md`). The UI says "will move to `…`" and shows
   the move as pending until it's done. **Move to album** is the same operation.
2. **Waiting for the rescan**: after the retag, Bears calls Navidrome `startScan`, polls
   `getScanStatus` until done, then moves. With no Navidrome configured, both steps happen at
   once (nothing to orphan). `core/navidrome_client.py` has `start_scan` but not
   `getScanStatus` yet.
3. **Album-wide edits are all-or-nothing.** An edit of album fields (album, album artist,
   release id, year) applies to every track of the album or none. Bears saves each file's old
   tags first; if any write fails, it restores the files already written, then triggers one
   scan. The seconds-long write window is accepted. The build issue's manual test must confirm
   the album's star lands on the new album id (`scripts/manual-env navidrome` before/after).
4. **Warnings**: the PID check runs on every save. "Doesn't change" saves without a prompt;
   "changes" or "unknown" asks first in plain words ("the album's star moves to the new
   album"). Editing one track's album fields gets its own message: "this track leaves
   *<album>* and becomes its own album". Same pattern as the importer's Replace warning.
5. **Undo**: every Library edit is recorded with the tags and path from before it; recent edits
   offer Undo. An undo is itself an edit and goes through the same checks (PID warning,
   two-step move, all-or-nothing). The same record serves the rollback in 3.

Cover changes and Separate artists never affect a PID, so they skip the check (as today).
