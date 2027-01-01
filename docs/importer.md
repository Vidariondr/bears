# Importer

How the importer behaves from the user's side, plus the rules behind it that aren't obvious
from the code. Terms are defined in `GLOSSARY.md`. The backend pipeline (watcher, matching
steps, endpoints, the 409 / `force` collision rule, the Reject area and its 7-day purge) is in
`backend/bears/modules/importer/README.md`. Incoming track states are in
`backend/bears/modules/importer/status.py`.

## Matching

- The fallback order is AcoustID → MusicBrainz, then iTunes/Deezer text search. If the tags
  are empty and AcoustID found nothing, a Candidate parsed from the filename is added, and a
  tags-only Candidate (the file's own tags) is always added. That way every Incoming track has
  something to review.
- A text-search hit only matched the query's words, so when the file has both a title and an
  artist tag, a hit that disagrees with them ranks below the tags-only Candidate (kept, not
  dropped). "Agrees" means equal after ignoring case, accents, punctuation, bracketed suffixes
  ("(Remastered)", "[Live]") and a trailing " feat. X" on the artist. Placeholder tags
  ("Unknown Artist") therefore win over a disagreeing hit; AcoustID outranks both.
- A MusicBrainz-backed match (AcoustID, or MusicBrainz in manual search) gives **one Candidate
  per Release**, so the user picks the edition. Its album, album id, year (the Release's own
  date, not the original year), disc, track number, release track id and cover all come from
  that one Release. Releases that would write identical tags are merged. The order is the
  Release whose title equals the file's album tag first, then official non-compilation Albums,
  then the rest, each earliest date first. At most 5 Candidates per identified track and 2 per
  manual-search recording. A Candidate whose Release isn't a plain Album shows its type.
- **Separate artists** (GLOSSARY.md): `artist`/`album_artist` are display strings; the
  Candidate's `artists`/`album_artists` lists name each artist Navidrome should create, and
  Accept writes them as the multi-valued `ARTISTS`/`ALBUMARTISTS` tags (an empty list writes
  none and removes the file's). Only MusicBrainz-backed Candidates have lists: the artist is
  the whole artist credit with its join phrases ("Calvin Harris feat. Rihanna"), the lists its
  credited names, and the album artist the Release's own credit (the recording's when a search
  leaves the Release's out). iTunes takes the album artist from `collectionArtistName`, Deezer
  from the album's artist when the response has one; neither gives lists, and Bears never splits
  a string into names itself. The tag comparison and the Candidate rows write the credit once
  with each artist Navidrome will create highlighted (`ArtistCredit`, shared with the album panel):
  the lists, else the string cut by Navidrome's split rules, mirrored in
  `BEARS_NAVIDROME_ARTIST_SPLIT` (JSON list, default Navidrome's) and served by
  `GET /api/importer/status`.
- Two Candidates are duplicates (only the first is kept) when they'd write the same title,
  artist, album, album artist, year, disc and track number.
- While a track is matching, the UI shows the current matching step (`matching_step`).
- Every Candidate has an `id`, assigned when it is created and stored with it. Accept, the
  pre-Accept check, cover picks and the stored choice (`chosen_candidate_id`) name a Candidate by
  it, so the list can grow without the selection shifting; an unknown id is a 409 ("reload").
  Manual search results are appended after de-duplication, in order.

## Review UI (`/importer`)

- The page has a list of Incoming tracks and a detail panel. A list row shows the file's own
  title and artist (its tags, else its filename without extension or bracketed junk), never
  the selected Candidate's. The single-track panel is laid out like the album panel: a sticky
  band with the cover (its caption and **Change cover** under it), the file name, "artist ·
  format · length" (the file's own artist tag; `length` on the served row), **Accept**,
  **Reject**, **Edit tags** (a form seeded from the selected Candidate, ending in Save &
  Accept) and the player. Under it, **Candidates** as rows (title; the artist credit; album ·
  year · type · track; source and confidence; the Adds to… / Replaces… badge) with the search
  box, and **Tags** ("In the file | Will be", changed values bold, a blank one the file's value
  "· kept"), then the Existing album.
- Tracks where matching found nothing show **No match found**, with manual search. Tracks that
  failed show an error panel. Both offer **Retry**.
- **Existing album**: a Candidate gets a badge when the Library already has its album, grouped
  like Navidrome's album PID (`bears.core.library.album_key`: the MusicBrainz Album Id, else
  album artist + album + release comment), wherever that album's folder is. The detail panel lists the album's
  Library tracks as a numbered tracklist with the slot this track would fill marked ("5.
  Levitating would go here"), and when the Candidate's disc + track number is already taken it
  warns and flags the track holding it instead; its
  Folder cover is the one in the album's folder (the first folder of a Scattered album). All
  computed when the track is served, and only for tracks awaiting review. The layout template
  still decides only where Accept puts the file. Its disc follows Move to album's rule (issue
  39, `bears.core.library.disc_joining`): when the album's tracks share one disc (a blank
  counting as disc 1) the Candidate takes it, blank included (`disc_cleared`: Accept removes the
  file's own); with several discs it keeps its own, warning when that is blank
  (`disc_warning`, shown in the detail panel and after Accept). Left alone: a recording-based
  Library Candidate's tracklist disc, a Replacement's, and on the Release the album is keyed by,
  a disc the album has no track on yet.
- **Library Candidates** (`importer/library_candidates.py`, fit in `bears.core.library.fit`):
  when a Candidate's recording (or, without a tags-only Candidate, the file's own tags) is on a
  *linked* Library album's cached tracklist (by recording id, then ISRC from the Candidate or
  the file, then normalised title + length within 3 s: "probably"), the row gets "Into
  *Discovery* (your Library)", one per album, on top: Missing-track fills first, then Album
  before other types before Compilation, then earliest date. Each says whether it fills a
  Missing track or duplicates one (never blocks Accept; a duplicate landing on the library
  file's path gets the usual Replace prompt). Its tags: album fields from the album's files,
  disc/track/release track id from the tracklist (release track id only for MusicBrainz),
  recording fields from the matched Candidate. Computed on every serve, never stored (except
  the accepted one, kept in the row's record); the id is derived from album + release track.
  No network calls: only albums with a cached tracklist are considered.
  **By album name** (`album_name_candidates`, linked or not): when a Candidate (or the file's
  own tags, as above) names a Library album's album artist (as the album key compares it) and
  its name once edition suffixes are dropped ("(Remastered)", "[Deluxe Edition]", " - 2009
  Remaster"; case, accents and punctuation ignored, the matcher's `_normalise(album=True)`;
  a number in what was dropped, other than a 4-digit year, must agree too, so "Vol. 1" and
  "(Part 2)" name other albums), but not its album key (another edition, or a MusicBrainz Album Id the album lacks: issue 29),
  the row gets "Into *Doolittle* (your Library)" too, `library_fit.kind` "joins", directly
  below the best stored Candidate (never first, so never the default pick; none when there is
  no stored Candidate to go below). Not for an album a stored Candidate already joins or a
  recording-based one already offers; one per album. Tags: the album's fields, everything else
  (track included) from the Candidate, the disc by the Existing album rule above. Accepting any Library Candidate clears the
  file's own MusicBrainz Album Id and release track id where the Candidate has none, so the
  track joins the album in Navidrome too.
- **Requested files** (`importer/requested_files.py`): the watcher links a file to the Download
  request (`bears.core.library.download_requests`) that arrived at its path
  (`pending_imports.download_request_id`). While that request is still `arrived` and its target
  still there, the row's top Candidate is what was asked for, above Library Candidates:
  - Redownload → **Replacement Candidate** (source `replacement`): "Replaces *Doolittle* track
    1 (your Library)", old → new format/bitrate/length, a length gap over 3 s flagged. Accept
    removes the download's Leftover tags, gives it the Library file's genre, composer, lyrics
    and embedded pictures, measures ReplayGain, then swaps it in through the edit engine
    (`replace_track_audio`, label "Redownload"): the track's tags as they are at Accept, the old
    file set aside 7 days, Undo in Recent edits; a new extension lands at the new path. 409
    (`X-Error-Code: replacement_refused`) while the track has a Pending move; the UI disables
    Accept then. Manual edit doesn't apply. `library-target` reports the track's own path, no
    collision.
  - Missing track → **pinned Library Candidate** ("Adds to *Discovery* in your Library · fills track 3 (requested)"),
    built like any Library Candidate from the tracklist entry, even when fit wouldn't find it;
    `library_fit.length_differs` against the tracklist length.
  - Discovery request with a recording id (`importer/picked_recording.py`, issue 40): no
    target, but that recording's MusicBrainz Candidate is served first, not pinned. Matching
    looks the recording up (`candidate_sources.recording_candidates`, Releases ranked as
    AcoustID's are) when no source proposed it. When AcoustID heard only other recordings, the
    list keeps its order and `review_warnings` says "This doesn't sound like the recording you
    picked in Discovery." (shown under the review band).
  - Accept or Reject closes the request (Accept closes it before registering the file, so the
    filled Missing track doesn't cancel it first).
- **Before Accept**, the UI calls `POST /pending/{id}/library-target`. If the target path
  already holds a library track, it shows an inline "already in your library" warning with the
  PID verdict (changes / doesn't change / unknown), and Accept becomes **Replace anyway**.
  The library file it replaces isn't deleted: Accept first copies it into a new folder of the
  set-aside area (`<state>/set-aside`, kept `KEEP_DAYS` = 7 days; a copy, so the library path
  is never empty for a Navidrome scan to catch), then moves the new file over it. When that copy
  can't be made, Accept changes nothing and says so. Accept has no Undo: the file is got back by
  hand from there. A replaced file of another format is moved there the same way.
- On Accept, Bears asks Navidrome to rescan (best effort). It records the final tags (read back
  from the file, so a value kept from the file is in them) and the
  library path, which **Recently handled** then shows.
- **Leftover tags** (GLOSSARY.md): Accept first removes every tag the file arrived with except
  the fields Bears writes, genre, lyrics (plain and synced), composer, ReplayGain and embedded
  pictures (`bears.core.tags.remove_leftover_tags`), then writes the final tags. So download
  comments and URLs, encoder names, BPM/key, copyright and other taggers' ids go, in every
  format, including an MP3's ID3v1 tag and APEv2 leftovers and a FLAC's
  ID3 tag. A field the final tags leave blank keeps the file's value (the tag comparison shows
  it as "2008 · kept"), except the Separate
  artists: Accept always writes both lists, so a download's own `ARTISTS` never outlives
  it. A kept date keeps only its year (`2016-07-21 12:35:21` becomes `2016`, like the year Bears
  writes itself); a date without a readable year stays as it is. Always on, and the review
  page doesn't list what goes. The keep list for Bears' own fields is derived from what
  `write_tags` writes, so a new written field is kept automatically.
- **ReplayGain** (setting `library.replaygain`: `on` or `off`, default `on`): after writing the
  tags and before the move, Accept measures the track with ffmpeg's `ebur128` filter and writes
  ReplayGain 2.0 track gain and true peak (−18 LUFS reference, `bears.core.replaygain`),
  replacing any the file had and removing any album gain/peak, which was computed for whatever
  album the uploader had. Opus also gets `R128_TRACK_GAIN` from the same measurement (Navidrome
  prefers the ReplayGain tag, so both are written and agree); its header gain is untouched.
  Album gain is never written. A failure never blocks Accept: the track goes in without
  ReplayGain and Accept's `warning` says so (joined with any cover warning). Off leaves the
  file's ReplayGain tags as they are. Exempt from the PID check (docs/navidrome-pid.md).
- The UI hides Accept for WAV/AIFF because they have no writable tags.
- **Reject** is only allowed for tracks awaiting review or in error. **Undo** brings the track
  back for review. Recently handled lists the accepts and rejects from the last 7 days.
- An Incoming track whose file disappears from the import folder is marked `missing`.

**Uploading.** **Upload files** in the Importer's header (with **Upload folder** under its ▾),
or files and folders dropped anywhere on the page, send files from the browser's computer into
the import folder, where the watcher picks them up like any other file (`uploads.py`,
`PUT /api/importer/uploads/{upload_id}?path=…`, one file per request as the raw body, streamed
to disk). Loose files land in the import folder itself; a folder keeps its name and its
subfolders (`CD1/`, `CD2/`), so it becomes an Incoming album. Only audio goes up (the
`AUDIO_EXTENSIONS`, WAV and AIFF included), plus a folder's `cover.*`, `folder.*` or `front.*`
JPEG or PNG; the browser skips and lists the rest, and the server refuses it again (422), as it
does a path with `..` or an absolute one. Each file streams into `.uploading/` (a dot-directory
the watcher skips) and is moved into place only once complete, so the watcher never matches half
a file. A taken name becomes `name (2).flac`; a top-level folder whose name is taken becomes
`Folder (2)`, the same for every file of that upload (the upload id ties them), so one album
uploaded twice makes two Incoming albums. No size limit. The panel under the header counts
files and MB, with **Cancel**: Cancel, or leaving the page, aborts the file being sent (the
server deletes its partial copy) and keeps the finished ones. A full disk fails that file with
"The server ran out of space" (507) and stops the upload; any other failure shows the server's
message for that file and goes on with the rest.

## Incoming albums

Several Incoming tracks reviewed and accepted together (`docs/specs/album-review.md`;
backend: `album_review.py` for the panel, `album_accept.py` for what it does).

- **Grouping:** the files in one subfolder of the import folder (2 or more; disc subfolders count
  as their parent) become one Incoming album as the watcher notices them. Files directly in the
  import folder never do. The list shows each Incoming album as a box: its heading opens the
  album panel, a member's row opens it with that file shown inline.
- **The album panel** offers album Candidates (one per Release), shows the chosen Release's
  tracks with each file on its track (`match_tracks`), Missing for a track with none, and the
  files on no track under **Not on this Release**. Clicking a file opens its track picker, path,
  format, length, player, "In the file | Will be", **Take out of album** and **Reject**.
  A file's track picked by hand is kept until another Release is chosen.
- **Edit tags** (beside Tracks) turns the album fields (Album, Album artist, Year, Genre,
  Separate album artists) and each track's Title, Artist and Separate artists into a form over
  the chosen Release's tags, saved as you type; changed fields are outlined and the band counts
  them. The Release's MusicBrainz ids stay. An edited Artist without Separate artists has none
  (Navidrome's split applies); the same for the album artist. Choosing another Release asks
  "Drop your N edits?" first. **Tag by hand** (under the Release list) drops Releases for a
  form: the album fields and one row per file (disc, track number, title, artist, Separate
  artists), prefilled from the files' tags and best Candidates, numbered in the files' order,
  the disc from a disc subfolder; Accept album then writes no MusicBrainz ids and waits until
  every row has a title and its own track number.
- **Take out of album** makes a member single again (the watcher won't regroup it); an
  Incoming album left with one member dissolves. **Break up** makes every member single.
- **Accept album** waits until every file is on its own track and none is still matching; the
  band says what holds it back. The library check runs for every file first (each through the
  Navidrome PID check, `bears.core.pid`): files whose library path holds a track are listed with
  their verdicts and the button becomes **Replace anyway**; a track number already taken in the
  Existing album the files join is flagged. Then a background job (`importer.accept_album`)
  gives each file the Release's album-wide tags plus its track's title, artist, Separate
  artists, disc and number (and the Release's MusicBrainz ids; a Deezer or unlinked Release
  clears the file's album and release track ids), removes Leftover tags, writes track
  ReplayGain as single Accept does (never album gain), and moves it into one album folder. The
  band shows "Adding 5 of 14…". While it runs nothing else changes the album (409). Navidrome
  is asked to rescan once per run that ends with files in since the last rescan.
- **A failure part-way** (a full disk, or anything else going wrong): the files already moved
  stay accepted, the rest stay in the Incoming album with the error and **Try again**, which
  carries on with them onto the same Release. A job a stop interrupted runs again from the
  start and skips the files already in. Before each file moves, its library path is checked
  again: a track that landed there since the plan stops it (unless Replace anyway was given
  for that file), and Try again's library check shows it.
- **After Accept album** the dropped folder is deleted once every file left in it is a
  companion file (images, `.cue`, `.log`, `.nfo`, `.m3u`/`.m3u8`, `.txt`, `.sfv`, `.md5`,
  `.accurip`), and any folder above it left empty; a folder still holding anything else (a
  member taken out, a `.part` download) stays. Never outside the import folder.
- **Reject album** Rejects every member (refused while one is still matching). **Recently
  handled** shows an Incoming album as one entry ("Accepted *Doolittle*, 8 of 14 tracks",
  "Rejected …, 12 tracks"); **Undo** on a rejected one brings every file and the Incoming album
  back.

## Cover art

- The **Cover art mode** setting (`library.cover_art_mode`: `embedded` or `file`, default
  `embedded`) sits in Settings next to the layout template.
- **Embedded mode**: Accept keeps the file's Embedded cover if it has one. Otherwise it
  downloads the selected Candidate's cover and embeds it as the front cover. It never touches a
  Folder cover.
- **File mode**: if the album folder already has a Folder cover (`cover.*`, `folder.*` or
  `front.*`, any case and image type), Accept leaves it alone. Otherwise it writes `cover.jpg`
  or `cover.png` (matching the bytes) from the selected Candidate's cover, falling back to the
  file's own Embedded cover. It then clears every embedded picture (back covers and booklets
  too), but only once the album has a Folder cover or there was no art at all: if the Folder
  cover can't be written, or the Embedded cover isn't JPEG/PNG, the embedded art stays. The
  Folder cover goes into the album folder just before the track is moved there.
- A failed download, or an image that isn't JPEG/PNG, never blocks Accept: the track goes in
  without that cover (in file mode, with the Embedded cover as the Folder cover if there is one)
  and the page shows the warning (`warning` on Accept's response, shared with ReplayGain).
- The detail band shows the cover Accept will produce, not simply the Candidate's, with a
  caption of its resolution and what Accept does with it, such as "1000×1000 · kept",
  "1200×1200 · will embed" or "600×600 · kept · embedded will be cleared" ("No cover" without
  one); where it comes from ("From iTunes", "Inside the file") is the caption's tooltip and
  Change cover's tiles. In embedded mode it
  adds "Navidrome will show the folder cover" when the album has one, since Navidrome's default
  cover priority puts the Folder cover first. The resolution is the image's natural size as the
  browser loaded it. The page reads the mode from `/api/settings` once per visit.
- A cover that isn't square (width ≠ height, no tolerance), such as a YouTube video thumbnail,
  gets a warning under the caption: "This cover isn't square (1280 × 720)." (issue 41). It is
  about the track's own cover: the Chosen cover, else the Embedded cover, sized from its JPEG/PNG
  header by `bears.core.covers.image_size` and served as `cover_warning`; the page shows it only
  while the preview shows that cover. Accept stays allowed and nothing is picked for the user.
- The Embedded cover is served by `GET /pending/{id}/cover`. Each Candidate's `folder_cover`
  names its Existing album's Folder cover, served by
  `GET /pending/{id}/folder-cover?candidate_id=ID` (404 for a new album or none).
- **Change cover** (a button beside the band's cover, while awaiting review) opens a modal of
  tiles, each with its source and resolution: the file's Embedded cover, the selected
  Candidate's album Folder cover (empty tiles when there is none, or the album is new), every
  Candidate's cover (one tile per distinct image), "Use default", an upload drop zone (or
  "Choose file…"), an image link box, and cover search results (see below). Picking any of them
  makes it the **Chosen cover**: `PUT /pending/{id}/chosen-cover` with `kind` `embedded`, `folder` or
  `candidate` (plus `candidate_id`), or `url` (plus `url` and a `source` label; for cover
  search and the link box, which sends `source` `url`). An upload is
  `PUT /pending/{id}/chosen-cover/upload`, multipart field `file`, recorded as source `upload`;
  its file name and declared type are ignored. The server downloads it and checks it's a JPEG
  or PNG (by its bytes) of at most 20 MB there and then, so a bad pick (other format, too large,
  dead link) fails in the modal (422, with a message the modal shows) and leaves any earlier
  Chosen cover alone. It's stored
  as `<data folder>/chosen-covers/<id>.jpg|png`, the data folder being the database's folder
  (`BEARS_DB_PATH`'s parent, `/app/state` in Docker), and served by
  `GET /pending/{id}/chosen-cover`; `chosen_cover.source` on the Incoming track says where it
  came from. It doesn't depend on the selected Candidate, so it stays when the user picks a
  different one, and survives reloads, until "Use default" (`DELETE .../chosen-cover`).
- On Accept a Chosen cover replaces what's there. Embedded mode: it becomes the front-cover
  picture, leaving back covers and booklets alone. File mode: it's written as `cover.jpg` or
  `cover.png` and every other Folder cover file in the album (`folder.webp`, `Front.png`, an old
  `cover.jpg`, ...) is set aside (`set_aside.replace_folder_cover`, the one the Library's
  Change cover uses), so the album ends with exactly one and never has none; then the
  embedded pictures are cleared as usual. The band's caption says so: "will replace embedded"
  (or "will embed"), or "will replace album cover" since it changes the cover of every track in
  the album.
- **Cover search** sits under the modal's tiles: a search box pre-filled with the selected
  Candidate's album artist and album, editable, searched on demand (never on open). `GET
  /api/importer/cover-search?q=` asks every cover search source at once (`bears.core.cover_search`, shared with the Library):
  iTunes album search (artwork rewritten to `1200x1200bb`), Deezer album search (`cover_xl`),
  and a MusicBrainz release search pointing at the Cover Art Archive's 1200px front cover, one
  per release group (`/release-group/{id}/front-1200`, so every edition collapses into one
  tile; a release without a group falls back to its own release cover), and, only when a
  Discogs personal access token is set (`BEARS_DISCOGS_TOKEN` in `.env`), a Discogs release search
  (`cover_image`, up to 600px; results with no image or Discogs' `spacer.gif` placeholder give
  no tile; one request per search). Up to 8 covers per source. Only Discogs needs a key;
  without the token it isn't asked and nothing names it. A source that fails is named in the answer's `failed` list and the modal
  says "Couldn't search X just now" under the others' results. Picking a result is a `url`
  pick whose `source` is `itunes`, `deezer`, `coverartarchive` or `discogs`. A Cover Art Archive tile may
  show the no-cover placeholder when that release group has no art. Tests and the smoke check
  swap the sources with `set_cover_search_sources`.
- The stored Chosen cover is deleted on Accept. Reject keeps it, since Undo can bring the track
  back; the watcher deletes it once the rejected file is purged, or the track goes missing.
- Candidate covers are high-res: iTunes artwork URLs are rewritten to `1200x1200bb`, Deezer uses
  `cover_xl`.
- Picture read/write/clear and Folder cover detection/writing (`find_folder_cover`,
  `write_folder_cover`) live in `bears.core.covers`, so the Library can reuse them.
  Pictures aren't part of any Navidrome PID expression, so writing them can't change a PID.

Known follow-ups: GitHub issues labelled `importer`.
