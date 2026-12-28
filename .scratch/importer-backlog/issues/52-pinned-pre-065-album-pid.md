# 52: A library scanned before Navidrome 0.65 keeps the old album PID, which Bears doesn't know

**What to build:** Bears' PID check uses `pid_album_expr` (`backend/bears/config.py:69`,
default `musicbrainz_albumid|albumartistid,album,albumversion`, Navidrome 0.65+'s global
default). But Navidrome 0.65 did not move existing libraries to that default: per its docs, "a
migration pins the old spec as a per-library Custom override for libraries already scanned", so
an install that has been running since 0.64 or earlier keeps
`musicbrainz_albumid|albumartistid,album,albumversion,releasedate` for that library. Bears maps
`releasedate` to the year tag (`core/tags.py:558`, `"releasedate": "year"`), so on such a library
a year edit on an album without a `musicbrainz_albumid` changes its album PID (and, through
`albumid`, its tracks' PIDs) while Bears' check, using the new default, says nothing changes. No
setting tells the user: `pid_album_expr` isn't in `.env.example` or the README.

Not a launch-promise break: an album PID change at the same path keeps every track's id,
favorites and playlist entries (re-observed on 0.66.0 below). What it costs is the album-level
warning: the album gets a new id (its star follows), and if only some tracks change, the album
splits and the part left behind loses the star, all without the Replace/edit warning
`LibraryCollision` gives for a known album PID change.

Evidence (2026-12-28, Navidrome 0.66.0 in `scripts/manual-env`):

- Navidrome's `library` table has `pid_album`, `pid_track` (the override, empty = "Use global
  setting") and `scanned_pid_album`, `scanned_pid_track` (what the last scan used). On a fresh
  0.66.0 install: `pid_album` `''`, `scanned_pid_album`
  `musicbrainz_albumid|albumartistid,album,albumversion`.
- The native API shows only the override: `GET /api/library` (admin) →
  `{"id": 1, "name": "Music Library", "path": "/music", "pidAlbum": "", "pidTrack": "", ...}`; no
  `scannedPid*` field.
- Docs: https://www.navidrome.org/docs/usage/configuration/persistent-ids/ (last modified
  2026-11-30): per-library PID overrides under Settings → Libraries → Persistent IDs, the 0.65
  pin, special values `folder`, `album_legacy`, `track_legacy`. `consts/consts.go` defaults are
  identical at v0.65.0 and v0.66.0.

Open for triage:
- Read the effective expression from Navidrome (`GET /api/library`'s `pidAlbum`/`pidTrack`,
  falling back to the global default when empty) instead of, or ahead of, `pid_album_expr`?
  Bears logs in as an admin? (The manual env does; check what a real install's
  `BEARS_NAVIDROME_USERNAME` needs.) Several libraries: which one holds a given file.
- A custom *global* `ND_PID_ALBUM` isn't visible through that API either; `install.md`'s "If
  you've customised Navidrome's config" (launch 12) has to name the setting either way.
- `album_legacy`/`track_legacy`/`folder`: does `parse_pid_expression` handle them?

**Blocked by:** None. Surfaced by launch 10's re-read of Navidrome 0.66's PID config.

**Status:** needs-triage

**Category:** bug

## Comments

- 2026-12-28, launch 12: `docs/install.md`'s "If you've customised Navidrome's config" now
  documents `BEARS_PID_ALBUM_EXPR` and tells a user whose library was scanned before 0.65 to set
  it to the old expression with `releasedate`. That covers "no setting tells the user"; Bears
  reading the per-library override itself is still this issue.
