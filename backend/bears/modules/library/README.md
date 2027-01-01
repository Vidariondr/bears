# library

The Library (see `GLOSSARY.md`): the artists, albums and tracks in the user's music folder, as
Bears knows them, and the screen for browsing and editing them: hand-editing tags and artwork (a
Folder cover via `bears.core.covers.write_folder_cover`), moving a track to another album, and
linking albums to Releases. Spec: `docs/specs/library.md`.
Like `importer`, every tag write or move goes through `bears.core.pid.check_pid_impact` first —
see `docs/navidrome-pid.md` for why, and the sequencing rule (retag, let a scan settle, then
move — or vice versa — rather than both at once) that avoids orphaning Navidrome favorites.

The Library's data (tracks, albums, the Library scan) lives in `bears.core.library`, not here,
so the importer can read it with this module disabled; the scan runs at startup and every
`BEARS_LIBRARY_SCAN_INTERVAL` seconds (default 3600) whether or not this module is enabled.
Endpoints: `POST /api/library/scan` (`{"full": true}` re-reads every file; a no-op while a scan
runs), `GET /api/library/scan` (the last scan's summary, and progress while one runs).

The album table (`service.py`, read-only): `GET /api/library/albums?q=&artist=&filter=&cursor=`
(keyset-paged, sorted by album artist, year, album; `artist` matches a whole name as album
artist or track artist after Navidrome's split rules), `GET /api/library/albums/{id}` (with its
tracks in disc/track order) and `GET /api/library/albums/{id}/cover` (Folder cover, else Embedded
cover, of the first track; 204 when none). Filter chips: `missing` (Has Missing tracks),
`scattered`, `unlinked` (No Release linked).

Release links and cached tracklists live in `bears.core.library.releases` (the scan links albums
whose files carry `musicbrainz_albumid`); the matcher is `bears.core.library.match_tracks`.
`GET /api/library/albums/{id}/release` returns the linked Release's tracklist, fetched from
MusicBrainz or Deezer the first time and cached after, each release track paired with the
album's track that is it (`track_id` null: a Missing track); 404 when nothing is linked, 502
when the source can't be reached. `POST .../release/refresh` fetches it again.

When an album's Release ids leave its files, its link follows the tracks rather than vanishing
(`bears.core.library.releases.settle_links`): a tags link whose tracks now form one album whose
files name no Release becomes a hand link there. That is what lets the Undo of Write Release to
files give the album its hand link back; it also means ids stripped outside Bears (and seen by a
scan) leave a hand link to the same Release.

Edits that move tracks (Edit track, Move to album, Edit album, Rename artist, Write Release)
take each track's sidecars (`Title.lrc`) along, and when a folder's last audio leaves, its
Folder cover goes along to the tracks' one new folder when that has no cover of its own;
otherwise the covers and empty sub-folders that would be all that's left are set aside with the
edit (Gather does the same). Folders they leave empty are deleted (`Edit.carry_companions`,
`prune_folders`), and Undo puts covers and set-aside files back, so no Leftover folder stays.

Leftover folders (`leftovers.py`; the listing is `bears.core.library.leftovers`):
`GET /api/library/leftover-folders` lists the folders with no audio under them (each with its
files, sizes and empty sub-folders, at album-folder level), and `POST .../delete`
(`{"paths"}`) moves everything in the picked ones to the set-aside area as one Library edit
("Delete 2 Leftover folders"; Undo puts them back). 409 when one is gone, has gained audio
since it was listed, or is, is in or holds a Dismissed folder. No track is touched, so no PID
check. Dismissed folders (#48, the library module's own `library_dismissed_folders` table): the
list's `dismissed` field names them (`[{path}]`, only ones still there: a gone one is forgotten
on that read), and neither they nor anything under them is listed or deleted. `POST
.../dismiss` (`{"paths"}`) dismisses listed Leftover folders (204; 409 `dismiss_refused` when
one is gone, has audio, or isn't on the list now: nothing is dismissed), `POST .../bring-back`
(`{"path"}`) brings one back (204). Neither changes a file, so neither is a Library edit.

Find Release (`bears.core.library.release_search`, Library ticket 18; the importer's album Candidates search with it too) links an album by hand, in Bears' database
only (no file is written, so no PID check): `POST .../release-search` (`{artist, album}`, each
defaulting to the album's own) searches MusicBrainz and Deezer with fielded queries, ranked by
track count against the album's files, then date against their year, then Official; a failed
source is named in `failed` ("MusicBrainz is busy, try again."). `POST .../release-preview`
(`{source, release_id}` or `{ref}`: a pasted release URL or id) pairs a Release's tracklist with
the album's tracks without storing anything. `PUT .../release` links it and caches the tracklist;
`DELETE .../release` unlinks (not an edit, no Undo). All three refuse (409) an album whose files
name its Release. Searches and fetches run inside `http.user_waiting()` (busy: 503).

Link all albums (`link_all.py`, Library ticket 33): `POST /api/library/link-all`
(`{retry_skipped}`) queues the `library.link_all` job (own lane, one at a time, resumable,
background HTTP pacing) that stores a Proposed Release per unlinked album
(`bears.core.library.proposals`: confident / ambiguous / none, dropped when the album's tracks
change or it is linked). `GET /api/library/link-all` (progress, `proposed`, `skipped`),
`POST /api/library/link-all/cancel`. Review: the `proposed` filter chip, each album row's
`proposal`, `GET .../albums/{id}/proposal` (the stored tracklist paired with the files, or an
ambiguous album's search results) and `POST /api/library/proposals/link` (`{album_ids}`: "Link
checked", hand links with the stored tracklists cached, no network).

Gather (`gather.py`, Library ticket 25): `GET /api/library/albums/{id}/gather` previews moving a
Scattered album's tracks to their layout paths (from → to, sidecars and a Folder cover moving
along, clashes, files staying behind, `blocked` reasons; 409 when the album isn't Scattered) and
`POST` runs it as one Library edit (`FileMove`s + `prune_folders`). `POST
/api/library/edits/{entry_id}/undo` (body `{"confirm": ...}` optional) undoes any edit-history
entry.

Change cover (`covers.py`): `PUT /api/library/albums/{id}/cover` (`{"url", "source"}`, a cover
search result or pasted link) and `PUT .../cover/upload` (multipart `file`) check the image
(422 with the user's message otherwise), then write it as one Library edit following the Cover
art mode: embedded mode embeds it as every track's front cover; file mode makes it the only
Folder cover of each folder holding the album's tracks and clears their embedded pictures. No
PID check (pictures aren't in any PID). Answers `{"entry_id"}` for that Undo. `GET
/api/library/cover-search?q=` is the shared `bears.core.cover_search`.

Router prefix: `/api/library`. Turned off by `library` in `BEARS_DISABLED_MODULES`.

## Running standalone

```
BEARS_LIBRARY_DIR=/tmp/bears-library-test uv run uvicorn bears.main:app --reload --app-dir backend
curl localhost:8000/api/library/status
```

Works against any library folder; doesn't require `importer`, `downloader`, or `discovery`.

Spelled two ways (`spellings.py`, library-backlog 03): `GET /api/library/spellings` lists the
artists credited under names that differ only in case, accents, hyphens and dashes, or
punctuation (`spelling_key`), computed from the Library tables on each request: each spelling
with its track count, plus the groups hidden by Not the same artist (`POST .../spellings/dismiss`
and `.../spellings/flag`, `{spellings}`; stored in `library_spelling_dismissals` by key and the
set of spellings, so a new spelling shows the group again). Use this spelling is Rename artist
with `also`: every other spelling renamed in one edit, one preview and one Undo, through its
PID check; nothing here writes tags.
