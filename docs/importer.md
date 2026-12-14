# Importer

How the importer behaves from the user's side, plus the rules behind it that aren't obvious
from the code. Terms are defined in `GLOSSARY.md`. The backend pipeline (watcher, matching
steps, endpoints, the 409 / `force` collision rule, the Reject area and its 7-day purge) is in
`backend/bears/modules/importer/README.md`. Incoming track states are in
`backend/bears/modules/importer/status.py`.

## Matching

- The fallback order is AcoustID → MusicBrainz, then iTunes/Deezer text search. If the tags
  are empty and AcoustID found nothing, a Candidate parsed from the filename is added, and a
  tags-only Candidate always comes last. That way every Incoming track has something to
  review.
- While a track is matching, the UI shows the current matching step (`matching_step`).
- **The Candidate list is never re-sorted.** Manual search results are appended after
  de-duplication, because Accept and the pre-Accept check pick a Candidate by its position in
  the list.

## Review UI (`/importer`)

- The page has a list of Incoming tracks and a detail panel. The detail panel shows the
  Candidate list, a comparison of the file's current tags against the chosen Candidate, a
  manual edit form, cover art and in-browser playback.
- Tracks where matching found nothing show **No match found**, with manual search. Tracks that
  failed show an error panel. Both offer **Retry**.
- **Existing album**: a Candidate gets a badge when its album folder already exists in the
  library. The album folder is whatever the layout template renders, so a custom template
  changes it. The detail panel lists that album's tracks and warns when the Candidate's track
  number is already taken. Both are computed when the track is served, and only for tracks
  awaiting review.
- **Before Accept**, the UI calls `POST /pending/{id}/library-target`. If the target path
  already holds a library track, it shows an inline "already in your library" warning with the
  PID verdict (changes / doesn't change / unknown), and Accept becomes **Replace anyway**.
- On Accept, Bears asks Navidrome to rescan (best effort). It records the final tags and the
  library path, which **Recently handled** then shows.
- The UI hides Accept for WAV/AIFF because they have no writable tags.
- **Reject** is only allowed for tracks awaiting review or in error. **Undo** brings the track
  back for review. Recently handled lists the accepts and rejects from the last 7 days.
- An Incoming track whose file disappears from the import folder is marked `missing`.

Known follow-ups: `.scratch/importer-backlog/`.
