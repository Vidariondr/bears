# importer

Watches the import-folder mount (polling every 5s, settling on files whose size is stable
across two consecutive polls so an in-progress slskd/yt-dlp download isn't picked up mid-write).
For each new file it enqueues an `importer.match` job (via the shared `bears.core.jobs.JobQueue`)
that:

1. Reads any existing tags (`matcher.read_existing_tags`).
2. Fingerprints via AcoustID and resolves the match through MusicBrainz, if `BEARS_ACOUSTID_API_KEY`
   is set.
3. Supplements with iTunes/Deezer text search.
4. Falls back to a low-confidence "tags-only" candidate if every external lookup fails or
   returns nothing, so there's always something to review.
5. When a row is served, each candidate is checked against the library for an Existing album
   (`existing_album.py`): the album folder is the directory part of the path the layout
   template would render, so it follows a customised template.

The result is a ranked list of candidates on a `PendingImport` row. The user reviews them via
`GET /api/importer/pending`, optionally switches to an alternate candidate, then
`POST /pending/{id}/accept` (or `/reject`, which leaves the source file untouched).

`accept` renders the target library path from the `library.layout_template` setting (see
`bears.core.settings_router` / the frontend Settings page), writes tags, and moves the file.
If a file already exists at that target path — a re-import colliding with a track Navidrome
may already have a Persistent ID for — it calls `bears.core.pid.check_pid_impact` first and
returns `409` with the reason instead of silently overwriting, unless `force: true` is passed.
A brand-new import has no existing PID to protect, so this is a no-op in the common case.

`musicbrainz_trackid`/`musicbrainz_albumid` are written back to file tags when the match
produced one (not every recording/release exists in MusicBrainz, so these are frequently absent
and simply omitted). FLAC/OGG/Opus take them as plain Vorbis comments; MP3 and M4A use the same
TXXX / freeform-atom mappings Picard uses, registered in `service.py`. WAVE/AIFF don't get any
easy-interface tag writes at all (title included) — mutagen never gives those two containers an
easy wrapper, a pre-existing limitation unrelated to MusicBrainz IDs specifically.

Router prefix: `/api/importer`.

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

Works without `tag_editor`, `audio_editor`, or `discovery` enabled.
