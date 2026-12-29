# importer

Watches the import-folder mount (polling every 5s, settling on files whose size is stable
across two consecutive polls so an in-progress slskd/yt-dlp download isn't picked up mid-write).
For each new file it enqueues an `importer.match` job (via the shared `bears.core.jobs.JobQueue`)
that:

1. Reads any existing tags (`bears.core.tags.read_tags`, via `matcher.read_existing_tags`).
2. Fingerprints via AcoustID and resolves the match through MusicBrainz, if `BEARS_ACOUSTID_USER_KEY`
   is set.
3. Supplements with the best hit of iTunes/Deezer text search. When the file has both a title
   and an artist tag, a hit that disagrees with them ranks below the tags-only candidate.
4. Falls back to a low-confidence "tags-only" candidate if every external lookup fails or
   returns nothing, so there's always something to review.
5. When a row is served, each candidate is checked against the Library tables for an Existing
   album (`existing_album.py`): a Library album with the album key the Candidate would get
   (`bears.core.library.album_key`), whatever folder it is in.

Every outside lookup goes through a Candidate source (`candidate_sources.py`): one interface
(`search(query, limit)` / `identify(path)`) that never raises, so a failing or unconfigured
source just contributes nothing. Which sources automatic matching and manual search ask is set
in one place, `CandidateSources`; tests swap in `FakeCandidateSource` (in the tests package) via
`set_candidate_sources`, never by monkeypatching HTTP clients. The Change cover modal's cover
search works the same way (`bears.core.cover_search`, shared with the Library; swapped with
`set_cover_search_sources`).

The result is a ranked list of candidates on a `PendingImport` row. The user reviews them via
`GET /api/importer/pending`, optionally switches to an alternate candidate, then
`POST /pending/{id}/accept` or `/reject`. Reject means "wrong file": it moves the file into
`<import_dir>/.rejected/<id>/` (the watcher ignores dot-directories and purges rejected files
older than 7 days). `POST /pending/{id}/undo-reject` moves it back for review;
`GET /api/importer/handled` lists Recently handled Incoming tracks (last 7 days).

`accept` renders the target library path from the `library.layout_template` and
`library.windows_compatible_names` settings (`settings_store.library_layout`; see
`bears.core.settings_router` / the frontend Settings page), removes Leftover tags
(`bears.core.tags.remove_leftover_tags`: everything but Bears' own fields, genre, lyrics,
composer, ReplayGain and embedded pictures), writes tags (a MusicBrainz Candidate's Release
comment, and its number of media, looked up once per Release by
`candidate_sources.with_disc_total`, among them), measures the track's
loudness and writes its ReplayGain track gain/peak (`bears.core.replaygain`; skipped when the
`library.replaygain` setting is `off`, and a failure only adds a warning to the response), and
moves the file.
If a file already exists at that target path — a re-import colliding with a track Navidrome
may already have a Persistent ID for — it calls `bears.core.tags.replacement_pid_impact` first
(which compares the library file's real tags, MusicBrainz IDs included, with what the retagged
Incoming file will hold once it replaces it) and returns `409` with the reason instead
of silently overwriting, unless `force: true` is passed. A brand-new import has no existing PID
to protect, so this is a no-op in the common case. A forced Accept keeps a copy of the file it
replaces in the set-aside area (`bears.core.library_edits.set_aside`) before the move, and
fails with nothing changed when it can't.

All tag reading/writing, field naming, and the MusicBrainz ID TXXX / freeform-atom registration
live in `bears.core.tags`; the importer never maps tag field names itself. WAVE/AIFF have no
easy tag interface in mutagen, so `accept` on one fails with `422` and leaves the file in the
import folder rather than silently importing it untagged.

Router prefix: `/api/importer`.

## Incoming albums

Several Incoming tracks reviewed together (`docs/specs/album-review.md`). Stored as an
`IncomingAlbum` row (`incoming_albums`: `id`, `folder`, `state_json`); each member's
`PendingImport.incoming_album_id` names it, and stays set after Accept or Reject.

- **By folder:** after a poll that noticed a new file (and on the first poll), the watcher runs
  `folder_albums.group_by_folder` over the in-flight Incoming tracks (requested files and
  members of a hand-grouped album left out) and puts each group into its folder's Incoming
  album, creating it the first time. `folder` is the absolute album folder (a disc subfolder's
  parent); None for an Incoming album grouped by hand. Membership only grows here.
- **By hand:** `POST /albums {member_ids}` (Review as an album,
  `album_accept.group_by_hand`) makes two or more single in-flight Incoming tracks one Incoming
  album with no folder; 409 for a member already in an album or a requested file
  (`PendingImportOut.requested`, `requested_files.is_requested`). From there it is handled like
  a folder's; Accept album has no folder to delete.
- **Shown** (`GET /albums`: `[{id, folder, member_ids}]`, `folder` relative to the import
  folder) only while at least 2 members are in flight; with fewer, its members are single
  tracks on the page.
- **`state_json`** is one JSON object of the user's choices, read with `IncomingAlbum.state`,
  changed with `set_state(key=value)` (None removes a key). Every key is optional; a ticket
  that stores a choice adds its key to this list instead of adding a migration. Keys in use:
  - `chosen_release` (album-review 02): the album Candidate the user chose, as `AlbumCandidate`
    JSON without `held`; absent: the top one is chosen. Accept album stores the one it accepts
    onto, so Try again carries on onto the same Release.
  - `placements` (album-review 03): member id → `"<disc>-<position>"` of the Release track the
    user put it on, or null for Not on this Release; lies over `match_tracks`'s placing.
    Dropped when another Release is chosen.
  - `left_out` (album-review 03): ids taken out of the album (or broken up from it); the
    watcher's folder grouping leaves them single.
  - `accept` (album-review 03): Accept album's progress, `album_state.AcceptState`: `status`
    (running | failed | done), `done`/`total`, `error`, `warnings`, `album` (its name),
    `candidate` (id, cover url), every `member_ids` it covers, the `plan` (per member: library
    `path`, `tags`, `clear`, `replace` = Replace anyway given for it) the job carries out, and
    `scanned` (members in at the last Navidrome rescan). While it isn't done the album is shown
    with any member left in flight; while it runs every action that changes the album is
    refused (409), and the row's version (`updated_at`) makes a write from a stale read fail
    instead of overwriting.
  - `rejected` (album-review 03): Reject album's `member_ids`, `album`, `at`; Undo removes it.
  - `tag_edits` (album-review 05): Edit tags, `AlbumTagEdits` JSON: `album` (album,
    album_artist, year, genre, album_artists) and `tracks` (`"<disc>-<position>"` → title,
    artist, artists), only the edited fields; laid over the Release's tags in
    `album_review.release_tags` (`album_tags.py`), the MusicBrainz ids kept. An edited artist
    without its own Separate artists writes none (Navidrome splits it). Dropped when another
    Release is chosen or Tag by hand starts.
  - `tag_by_hand` (album-review 05): Tag by hand's form, `HandTags` JSON (`album` fields and a
    row per member: disc, track, title, artist, artists); while it's there no Release is used
    and Accept album writes the form with no MusicBrainz ids. Dropped when a Release is chosen.
  - `chosen_cover` (album-review 06): the album's Chosen cover, `{source, url, at}`; the image
    is in the Chosen cover store under `album-<id>` (`album_cover.store_id`). Dropped by Use
    default and once Accept album is done; the watcher prunes the image once no member could
    still be accepted. `accept.cover` keeps Accept album's one cover: `{plan, chosen}`, the
    plan one of `{kind: chosen}`, `{kind: file, path}`, `{kind: url, url}`,
    `{kind: embedded, member_id}`, or null (nothing to write: a library Folder cover kept).
- **Changing the tags** (album-review 05): `PUT /albums/{id}/tag-edits` (all the edits; empty:
  Undo my changes), `POST /albums/{id}/tag-by-hand` (starts it, prefilled from the files),
  `PUT /albums/{id}/tag-by-hand` (saves the form).
- **Acting on it** (`album_accept.py`, album-review 03): `PUT /albums/{id}/placements/{member}
  {track}`, `POST /albums/{id}/members/{member}/take-out`, `POST /albums/{id}/break-up`,
  `POST /albums/{id}/library-check` (per member: target path, PID verdicts, track number taken),
  `POST /albums/{id}/accept {force}` (also Try again: queues `importer.accept_album` on its own
  lane), `GET /albums/{id}/accept` (its progress, also once the album is gone), `POST /albums/{id}/reject`, `POST /albums/{id}/undo-reject`, `GET /albums/handled`
  (Recently handled's album entries). The job runs `service.accept_into_library` per file (the
  same step single Accept uses) and asks Navidrome to rescan once.
- **The album panel** (`album_review.py`, album-review 02): `GET /albums/{id}` computes the
  album Candidates (the Releases the members' Candidates name, then a fielded MusicBrainz +
  Deezer search for their shared album artist + album, then the Library albums they fit) and
  the chosen Release's tracklist with each member placed by `match_tracks`; nothing but the
  choice is stored, so a member finishing matching shows on the next serve. Fetched
  tracklists and searches are kept in memory a while. `PUT /albums/{id}/release` chooses one
  (an album Candidate or a search result); `POST /albums/{id}/release-search {query}` is the
  search box. A Deezer Candidate carries `deezer_album_id` for this.

## Running standalone

```sh
mkdir -p /tmp/bears-import-test/{import,library}
BEARS_IMPORT_DIR=/tmp/bears-import-test/import \
BEARS_LIBRARY_DIR=/tmp/bears-import-test/library \
BEARS_DB_PATH=/tmp/bears-import-test/bears.db \
uv run uvicorn bears.main:app --reload --app-dir backend

# separate terminal: drop a real audio file in, then poll
cp some-track.flac /tmp/bears-import-test/import/
sleep 11  # two poll cycles for the size-settle check
curl localhost:8000/api/importer/pending
```

Works without `library`, `audio_editor`, or `discovery` enabled.
