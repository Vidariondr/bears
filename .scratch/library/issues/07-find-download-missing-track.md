Type: grilling
Status: resolved

# Find download for a Missing track

## Question

What does "Find download" on a Missing track row do? A Redownload request (**Handoff contracts
for trimming and redownload**, `05-handoff-contracts.md`) points at an existing Library track;
a Missing track has none. Is it the same `download.request` job and core requests table with a
Release + track position instead of a track id, and does the arrived file show up in the
importer as a Library Candidate that fills that Missing track (**When an Incoming track fits an
album**, `03-incoming-fit.md`)? Can a whole album's Missing tracks be requested at once?

## Answer

Resolved 2026-12-18 (grilling with the user). New term in `GLOSSARY.md`: **Download request**.

1. **One requests table.** The core table from **Handoff contracts for trimming and
   redownload** (`05-handoff-contracts.md`) becomes a table of Download requests. Each row
   targets either a Library track (Redownload) or a Library album + release track id (Missing
   track). The job (`download.request`), statuses and flow are the same: the downloader records
   the arrived file's import-folder path, and the importer looks the row up by that path.
2. **Pinned Library Candidate.** The arrived file gets "Fills track 3 of *Discovery*
   (requested)", sorted above everything, even when ordinary fit matching wouldn't find it.
   Tags: recording-level fields (title, artist + Separate artists, recording id, ISRC) and
   position from the cached Release tracklist; album-level fields copied from the album's files
   at Accept; the download's own tags are removed as Leftover tags; ReplayGain is measured. A
   length difference over 3 s from the tracklist is flagged as a likely different version.
3. **Search text**: track artist from the tracklist (else album artist), title, album name,
   duration, request id.
4. **Whole album**: "Find all missing (N)" on the album makes N per-track requests. The
   contract stays per-track; the downloader may satisfy several from one folder internally.
5. **Row states**: "Download requested", then "Waiting in import" (links to the Incoming
   track), or "Download failed" with Retry. Closes on Accept, Reject or failure; after a Reject
   the row is plain Missing again with "Find download".
6. **Missing track goes away first** (filled by another Accept, album relinked or unlinked):
   the request closes and a not-yet-arrived download is cancelled. A file that still arrives is
   an ordinary Incoming track; the normal fit check flags it as a duplicate where it applies.
7. **Downloader module disabled**: "Find download" and "Find all missing" are hidden.
