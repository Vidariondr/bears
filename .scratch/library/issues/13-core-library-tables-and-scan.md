# 13: Core Library tables and the incremental Library scan

**What to build:** Bears' own record of the music folder in `bears.core`: tracks and albums
grouped like Navidrome's album PID, filled and kept current by an incremental Library scan
(startup, hourly, on request), with the job queue able to run it without blocking imports.

**Blocked by:** 12 (Rename the tag_editor module to library)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: `.scratch/library/spec.md`. Decisions: ticket 10 (`issues/10-outside-changes-rescan.md`),
map Notes (grouping, scale).

## Agent Brief

**Summary:** Add `bears.core.library`: Library tables, album grouping, Scattered detection and the
Library scan job, plus the job-queue changes a long job needs.

**Current behavior:**
- Nothing in Bears knows what is in `settings.library_dir` (`/data/library`); the importer looks at
  folders on disk when it needs to (`modules/importer/existing_album.py`).
- `bears.core.jobs.JobQueue` drains one job at a time: `_run_once` takes the oldest `queued` row,
  marks it `running`, awaits its handler, marks it `done`/`failed`. A long job blocks every other
  job (e.g. `importer.match`). A job left `running` when the process stops is never picked up
  again (only `queued` rows are selected). No progress, no cancel.
- `AUDIO_EXTENSIONS` lives in `modules/importer/matcher.py:31`
  (`{".mp3", ".flac", ".m4a", ".ogg", ".oga", ".opus", ".wav", ".aiff", ".aif"}`).

**Desired behavior:**

*Job queue*
- Long jobs don't hold up others: a job type can be registered as its own lane (one job at a time
  per lane, lanes run concurrently); `library.scan` and later `library.link_all` (issue 33) use
  their own lanes; everything else keeps the shared lane.
- On startup, jobs found `running` go back to `queued` (handlers must be safe to resume).
- A running job can report progress (`done`, `total`, short text) and be asked to cancel (the
  handler checks a flag between units of work). Exposed through a small core API used by modules.

*Tables (Alembic migration in `backend/migrations/versions`)*
- Library track: path (unique), size, mtime, every field of `TrackTags`, format/bitrate/length,
  album key, last-scanned time. `TrackTags` gains a read-only `isrc` (ID3 `TSRC`, Vorbis `ISRC`,
  MP4 `----:com.apple.iTunes:ISRC`): read and stored, never written by `write_tags` (no tag or
  Candidate carries an ISRC today; issues 17 and 29 match on it).
- Library album: album key (`musicbrainz_albumid` when the files have one, else normalised album
  artist + album, the same grouping as the default `pid_album_expr`), display album/album artist/
  year, track count, scattered flag + its folders.
- Library scan state: last run start/end, counts added/removed/changed/unreadable, unreadable paths,
  whether the first scan has completed.

*Library scan (`library.scan` job)*
- Walks `library_dir`, stats every audio file (`AUDIO_EXTENSIONS`, moved to `bears.core`); re-reads
  tags (`core.tags.read_tags`) only when mtime or size differs from the table. "Full rescan"
  re-reads every file.
- Outside move pairing within one scan: a file gone + a new file with the same size and the same
  audio tags is the same track (its id, and so later Undo history / Download requests / Pending
  move, stays). Otherwise removal + addition.
- Removed files delete their track row; an album with no tracks left is deleted.
- Unreadable audio files stay out of the tables and are listed in the scan state.
- Files with an edit in flight or a Pending move are skipped (an "in use" registry other code can
  mark; empty until issue 19 uses it).
- One scan at a time: requesting a scan while one runs is a no-op.
- Runs at startup and every `BEARS_LIBRARY_SCAN_INTERVAL` seconds (default 3600, `0` = off), in the
  core app lifespan (not the library module: the importer depends on the tables even when the
  library module is disabled, ticket 03 point 8).
- Progress reported through the job queue ("12,340 / 30,112 files").

*Scattered* (ticket 08 point 1): an album's tracks don't share one album folder; sibling folders
under one parent, each holding tracks of a single disc number (disc tag), count as one folder.
Never judged from the layout template.

*Register a file Bears just wrote*: `register_file(path)` (and `forget_file(path)`) updates the
tables at once and records the new mtime/size, so the next scan doesn't see Bears' own write as an
outside change. Used by issue 14 and every edit.

*API in the library module* (read-only for now): `POST /api/library/scan` (`full` flag),
`GET /api/library/scan` (state + progress).

**Key interfaces:** `bears.core.library` (tables, `register_file`, `forget_file`, `album_key`,
scan entry point); `JobQueue.register(type, handler, lane=...)`, progress/cancel API.

**Acceptance criteria:**
- [ ] Tests on a temp music folder with real fixture files: first scan finds every track and album;
      an untouched file isn't re-read (assert via a read counter or by corrupting it without changing
      mtime/size); a retagged file (new mtime) is re-read; a removed file and its now-empty album
      disappear; an outside move (rename) keeps the track id; an unreadable `.mp3` is listed, not
      added
- [ ] Grouping: two folders with the same album artist + album form one album flagged Scattered;
      `Album/CD1` + `Album/CD2` with disc tags 1 and 2 is not Scattered; two different
      `musicbrainz_albumid`s with the same name are two albums
- [ ] A long `library.scan` doesn't delay a queued `importer.match` job
- [ ] A job left `running` is re-queued at startup
- [ ] `register_file` after a write: the next scan reports 0 changed
- [ ] The full pre-commit hook passes

**Out of scope:** the screen (15), Release links (17), Accept registering its track (14), edits.
