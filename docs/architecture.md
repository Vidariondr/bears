# Architecture

## Module boundary rule

`backend/bears/modules/*` may only import from `bears.core` and from their own package —
never from another `modules/*` package. This is what lets discovery, downloader, importer,
library, and audio_editor be built, tested, and (via config) disabled independently.

Handoffs between modules happen through shared state, not direct calls:

- **The filesystem**: `downloader` writes finished files into the import folder; `importer`'s
  watcher picks them up from there. Neither imports the other.
- **The jobs table** (`bears.core.jobs`): any module can enqueue a job type; whichever module
  registered a handler for that type processes it.
- **Shared `core` tables**: `Job` and `Setting` live in `bears.core.models`, owned by core, not
  by any one module.

Each module ships its own `README.md` describing what it does, its router prefix, and how to
exercise it standalone (pointing it at a scratch folder, hitting its router directly) without
the rest of the app running.

Any module can be fully turned off by listing its name in `BEARS_DISABLED_MODULES`
(comma-separated; the names in `MODULES` in `backend/bears/config.py` are public, so a renamed
module keeps its old one in `MODULE_OLD_NAMES`). `backend/bears/main.py` then doesn't mount its
router (its `/api/...` paths 404), holds its job types (their jobs stay queued, unrun) and doesn't
start its timers; the frontend (`GET /api/modules`) drops its page and nav entry, and other modules
drop links into it. Its stored data is left alone, so enabling it again carries on.

## Cross-cutting routers vs. content modules

Not everything that needs an HTTP endpoint is a content module. Settings (`core/settings_router.py`)
is infrastructure shared by multiple modules — e.g. `importer`'s library file-layout template
is something `library` will also need to read later — so it lives directly under
`bears/core`, not under `modules/`, and is mounted **unconditionally** in `main.py` (it can't
be disabled), the same way `/healthz` is. Disabling and the boundary rule only apply to the 5
content modules themselves.

## Adding a new module

1. Create `backend/bears/modules/<name>/` with `router.py`, `service.py`, `models.py`,
   `README.md`.
2. Add its name to `MODULES` in `backend/bears/config.py` (a public name from then on).
3. In `main.py`, add its router to `_MODULE_ROUTERS`, its job registration and job types to
   `_MODULE_JOBS`, and anything it runs beside the job queue (a timer, a watcher) to
   `_MODULE_BACKGROUND`; each table is applied only when the module is enabled.
4. If the frontend needs a page for it, add `frontend/src/modules/<name>/index.tsx` and a
   route + nav entry in `frontend/src/app/` (`modules.ts`, keyed by the module's name).
5. Only depend on `bears.core` — not on another module's `service.py` or `models.py`.

## Shared kernel (`bears/core`)

| File | Purpose |
|---|---|
| `db.py` | Async SQLAlchemy engine/session for the SQLite app-state DB |
| `models.py` | `Job` and `Setting` ORM models |
| `jobs.py` | Persistent, in-process async job queue (no Redis/Celery): lanes (one job at a time each, side by side; `library.scan` has its own), interrupted jobs re-queued at start, progress and cancel via `current_job()` |
| `library/` | The Library tables (tracks, albums grouped like Navidrome's album PID, Scattered flag, scan state), the incremental Library scan job, `register_file`/`forget_file` for Bears' own writes, the "in use" registry the scan skips, a track's file for a preview player (`audio.track_file`), the same-track rule Discovery matches by (`same_track`) and Download requests. In core so the importer and Discovery can read it |
| `library_edits/` | The Library edit engine: every tag write, move, cover or audio swap of a Library track (preview with the PID verdict, all-or-nothing apply, Pending moves that wait for a Navidrome rescan, sidecars and Folder covers moving along, the set-aside area, Undo). In core so the importer (Redownload) and the audio editor hand over through it |
| `cover_search.py` | Cover search (iTunes, Deezer, Cover Art Archive, and Discogs when `BEARS_DISCOGS_TOKEN` is set) for the importer's and the Library's Change cover; tests swap its sources |
| `pid.py` | Navidrome PID expression parser + impact checker — see `navidrome-pid.md` |
| `tags.py` | `TrackTags` + reading/writing a file's tags via mutagen (incl. MusicBrainz IDs) and `pid_impact` — the Navidrome PID verdict for writing new tags onto an existing file |
| `navidrome_client.py` | Subsonic API client (ping, trigger scan, ...); its errors never hold the `u`/`t`/`s` credentials (`redact`) |
| `covers.py` | Embedded and Folder covers (JPEG/PNG by their bytes), downloading one from a link, and `cover_response`: every endpoint serving a cover goes through it (JPEG/PNG only, `nosniff`) |
| `request_guard.py` | In front of every route: the Host allowlist (`BEARS_ALLOWED_HOSTS`, against DNS rebinding; websockets too), refusing cross-site non-GETs (CSRF), and the security headers on every response |
| `files.py` | Atomic file write/move helpers, `cover.jpg` writer |
| `library_layout.py` | Renders a library file path from a user-configurable template + tags, with path-escape sanitization |
| `settings_store.py` / `settings_router.py` | Generic DB-backed settings get/set + `/api/settings` |
| `metadata_apis/` | Thin clients for AcoustID, MusicBrainz, iTunes, Deezer, Discogs (token-only), ListenBrainz (a user's Playlists, no token), and Cover Art Archive image URLs |
| `http.py` | The one place outbound httpx clients are made (per-service timeout, redirects, the `Bears/<version> ( <contact> )` User-Agent; for cover links, local and private addresses refused on every redirect hop); tests swap its transport and name lookup |
| `version.py` | Bears' version (from the package metadata, so pyproject's) and `REPOSITORY`, the one owner/repo constant |

## Why no Redis/Celery

Bears is a single-user, single-container, self-hosted tool. A SQLite-backed jobs table plus
a few asyncio worker loops (one per lane) gives persistence across restarts without an extra service to run,
back up, or reason about. Revisit this only if usage ever needs concurrent multi-worker
processing, which a single-user tool shouldn't.
