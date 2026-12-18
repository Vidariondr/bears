Type: grilling
Status: resolved

# Handoff contracts for trimming and redownload

## Question

What job type or folder does 'send to audio editor' and 'redownload' use, and how does a redownloaded file replace only the audio of a specific Library track, keeping its tags?

## Answer

Resolved 2026-12-18 (grilling with the user).

**Trimming**

1. **A link, not a job or folder.** "Send to audio editor" opens the audio editor on the Library
   track (`/audio-editor?track=<library track id>`); it trims the file in place and updates the
   Library tables through `bears.core`. Button hidden when the audio editor module is disabled.
2. **Undoable.** A trim is a Library edit: the untrimmed file is kept aside for 7 days and Undo
   puts it back. No tags change, so no PID check and no prompt.
3. **Library tracks only.** Trimming Incoming tracks is out of scope for this map.

**Redownload** (new terms in `GLOSSARY.md`: Redownload, Replacement Candidate)

4. **Reviewed, never a blind swap.** The new file lands in the import folder and is an Incoming
   track whose top Candidate is a **Replacement Candidate**, "Replaces *Discovery* track 1 (your
   Library)", sorted above everything, Library Candidates included. Accept is a Replace; Reject
   works as usual.
5. **Request = jobs-table job.** The Library enqueues `download.request` with the search text
   (artist, title, album, duration) and a request id. The track shows "Redownload requested".
   Button hidden when the downloader module is disabled. One request is one track.
6. **The link lives in a core table of redownload requests** (request id, Library track id,
   status, arrived file path). The Library creates the row; the downloader records the finished
   file's import-folder path on it; the importer looks the row up by path when it notices the
   file. No sidecar files. Generalized to Download requests, which also cover Missing
   tracks, by **Find download for a Missing track** (`07-find-download-missing-track.md`).
7. **Tags written on Accept**: the Library track's tags as they are *at Accept*, every field
   Bears writes plus what Accept normally keeps (Separate artists, genre, lyrics, composer,
   Embedded cover); the download's own tags are removed as Leftover tags. ReplayGain is
   measured again. The old file is kept aside for 7 days for Undo.
8. **Format may change** (MP3 → FLAC): the new file goes at the path its new extension gives,
   the old one is set aside. Same tags, so same track PID, and Navidrome matches it as a move;
   no retag, so no wait for a rescan. The Candidate shows old → new format, bitrate and length,
   and flags a length difference over 3 s as a likely different version.
9. **Ending**: the request closes on Accept, Reject or job failure; the Library shows
   "Redownload failed" with Retry on failure. If the Library track no longer exists when the
   file arrives, it is an ordinary Incoming track with no Replacement Candidate.

**Both**

10. **Pending move blocks them.** While a track has a Pending move, the trimmer opens read-only
    and a Replacement Candidate's Accept is disabled, each with "waiting for Navidrome to
    rescan"; they re-enable when the move is done.
