# 31: Requested files in the importer: Replacement Candidate and pinned Library Candidate

**What to build:** When a file that answers a Download request arrives in the import folder, the
importer gives it a Replacement Candidate (Redownload) or a pinned Library Candidate (Missing
track), sorted above everything, and closes the request on Accept or Reject.

**Blocked by:** 30 (Download requests), 29 (Library Candidate), 19 (The Library edit engine)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: stories 28–29. Decisions: ticket 05 points 4, 6–10 (term **Replacement Candidate**),
ticket 07 points 2, 5–6.

## Agent Brief

**Summary:** The importer side of Download requests.

**Desired behavior:**
- When the watcher notices a file, it looks up an open Download request by that import path
  (`bears.core`, issue 30) and links the Incoming track to it.
- **Redownload → Replacement Candidate** "Replaces *Discovery* track 1 (your Library)", sorted
  above every other Candidate (Library Candidates included). It shows old → new format, bitrate and
  length, and flags a length difference over 3 s as "likely a different version".
  - Accept = Replace: tags are the Library track's tags **as they are at Accept** (every field
    Bears writes, plus Separate artists, genre, lyrics, composer, Embedded cover); the download's
    own tags are removed as Leftover tags; ReplayGain measured again. The new audio goes through
    the edit engine's audio replacement (issue 19): old file set aside 7 days, Undo available in
    the Library's Recent edits. Same tags → same track PID, no prompt, no wait for a scan.
  - Format change (MP3 → FLAC): the new file goes to the path its new extension gives; the old one
    is set aside; Navidrome sees a move with an unchanged PID.
  - Accept is disabled while the Library track has a Pending move ("waiting for Navidrome to
    rescan").
- **Missing track → pinned Library Candidate** "Fills track 3 of *Discovery* (requested)", sorted
  above everything, even when ordinary fit (issue 29) wouldn't find it. Tags: recording-level
  fields and position from the cached tracklist, album-level fields copied from the album's files
  at Accept; Leftover tags removed; ReplayGain measured; length difference over 3 s flagged.
- **Closing**: Accept or Reject closes the request (Reject: the Library row goes back to its
  pre-request state). If the Library track (or the Missing track) no longer exists when the file
  arrives, it is an ordinary Incoming track with no special Candidate.
- Other Candidates are still offered below (the user may decide it's something else).

**Acceptance criteria:**
- [ ] HTTP-seam tests (write the request's arrival by hand via the core API, drop the file in the
      import folder): Replacement Candidate on top; Accept keeps the Library track's tags at Accept
      time (edit a tag between arrival and Accept to prove it), replaces audio, sets the old file
      aside, Undo restores it; MP3 → FLAC lands at the `.flac` path
- [ ] Pinned Library Candidate fills the Missing track with tracklist position; request closes
- [ ] Reject closes the request; a request whose track is gone gives an ordinary Incoming track
- [ ] Accept disabled during a Pending move
- [ ] The full pre-commit hook passes

**Out of scope:** the downloader.
