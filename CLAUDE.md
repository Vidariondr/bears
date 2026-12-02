# Bears

Self-hosted music discovery, download, and library management tool that sits alongside an
existing Navidrome server: ListenBrainz/Deezer discovery, slskd/yt-dlp downloading, import with
metadata matching, a manual tag editor, and an audio trimmer. Brown/yellow bear-with-headphones
theme. No login currently (may add later).

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy (async) + SQLite, Alembic |
| Backend tooling | uv |
| Frontend | React + TypeScript + Vite + Tailwind CSS v4, react-router |
| Frontend tooling | pnpm |
| Background jobs | In-process asyncio worker, persisted in a SQLite `jobs` table — no Redis/Celery |
| Dev environment | Nix flake (`flake.nix`) — `nix develop` provides python/uv/node/pnpm/ffmpeg/chromaprint |
| Deployment | Single Docker image (multi-stage: pnpm builds frontend, then uv/python runtime serves API + static files); Navidrome and slskd run as sibling containers (`docker-compose.yml`) |

## Module boundary rule

`backend/bears/modules/{discovery,downloader,importer,tag_editor,audio_editor}/` each only
import from `bears.core` and themselves — never from each other. Handoffs happen via the
filesystem (import folder) or the shared jobs table, not direct calls. Each module's router is
mounted behind a `BEARS_MODULE_<NAME>_ENABLED` flag so any one can be disabled. Full rule and
rationale: `docs/architecture.md`.

## Navidrome PID rule

Any code that edits tags or moves library files **must** call
`bears.core.pid.check_pid_impact` first and surface the result before committing the change —
this is what stops Bears from silently orphaning a user's Navidrome favorites/playlists.
Full research + sources: `docs/navidrome-pid.md`.

## Running locally

```sh
nix develop
uv sync --dev && uv run alembic upgrade head
uv run uvicorn bears.main:app --reload --app-dir backend --port 8000
# separate terminal:
cd frontend && pnpm install && pnpm dev
```

Full stack as it ships in production:

```sh
cp .env.example .env   # fill in credentials
docker compose up --build
```

## Testing

```sh
uv run pytest
cd frontend && pnpm build   # TS type-check; no frontend test suite yet
```

## Current state / next steps

**`importer` is implemented for real; the other 4 modules are still stubs.** What exists:

- Scaffold (previous session): repo structure, Nix dev shell, FastAPI app factory, `core`
  kernel, 5 module packages, frontend shell, Dockerfile + docker-compose.yml.
- `bears.core.pid` — PID expression parser + impact checker (9 tests).
- A cross-cutting, non-module settings layer: `bears.core.settings_store` /
  `settings_router.py`, mounted unconditionally (not behind a module flag) since it's
  infrastructure other modules read, not content any one module owns.
  `GET/PUT /api/settings`. One setting so far: `library.layout_template`.
- `bears.core.library_layout.render_library_path` — renders a library file path from that
  template + tags, with path-escape sanitization (tested against traversal/absolute-path
  injection via crafted tag values).
- **`importer` module, fully implemented**: `watcher.py` polls the import folder (5s,
  size-settle check so in-progress downloads aren't grabbed mid-write) and creates a
  `PendingImport` row + enqueues an `importer.match` job per new file. `matcher.py` fingerprints
  via AcoustID → MusicBrainz, supplements with iTunes/Deezer text search, dedupes, ranks, and
  checks album-fit against the library folder directly — gracefully degrading to a
  tags-only candidate if every external lookup fails. `service.py` handles accept/reject;
  `accept` is the first real use of `core.pid.check_pid_impact` (only matters on a re-import
  collision — a brand-new file has no existing PID to protect) and triggers a best-effort
  Navidrome rescan. Frontend has a real review page (`/importer`) and a Settings page
  (`/settings`, outside the module nav since it's cross-cutting).
- Verified working end-to-end: `uv run pytest` (23 tests — pid, library_layout, matcher
  ranking/dedupe/degradation, service PID-collision branch), `pnpm build`, and a full manual
  run (synthetic FLAC → watcher → match → `GET /pending` → `accept` → file lands at the
  rendered library path, tags written, import folder empty).
- First round of real-world testing fixes (2026-12-01): `core.files.atomic_move` now falls
  back to copy+delete on `EXDEV` (`/data/import` and `/data/library` are separate Docker
  volumes, so `os.replace`'s in-place rename can't cross them — this was crashing every
  accept with a 500); added `.oga` to `matcher.AUDIO_EXTENSIONS`; added a manual
  `POST /api/importer/rescan` (+ "Rescan folder" button on `/importer`) that calls
  `ImportWatcher.poll_once()` directly instead of waiting for the 5s poll.
- Second round of fixes, caught by `/code-review` on the first round's diff (2026-12-02):
  `core.files._cross_device_move` now calls `shutil.copymode` so the EXDEV copy+delete fallback
  preserves the source file's permissions instead of leaving it at `mkstemp`'s owner-only 0600
  (which could leave Navidrome, running as a different container user, unable to read newly
  imported files); a failed `os.unlink(src)` after a successful copy now logs a warning instead
  of raising past the point where `dst` already has the file, so `service.accept_pending` can
  still commit `status = "accepted"` instead of 500ing with the track already duplicated into
  the library; `ImportWatcher.poll_once` now holds an `asyncio.Lock` around its scan/enqueue
  body so the background 5s loop and the manual `/rescan` endpoint can't race and double-enqueue
  the same settled file.
- Third round of fixes, from real-world testing (2026-12-02): `ImportWatcher` only ever
  created `PendingImport` rows — it never reconciled a row against the filesystem afterwards,
  so a file the user deleted by hand (outside accept/reject) stayed in the `/importer` review
  list forever. `poll_once` now also marks any row not in a terminal status (`accepted`,
  `rejected`, `missing`) as `"missing"` once its `source_path` no longer exists on disk, which
  drops it out of the frontend's `needs_review` filter. Also closed the Unicode-sanitizer gap
  flagged below: `library_layout.sanitize_component` now strips Unicode `Cf`/`Cc` categories
  (control/format chars, e.g. bidi control U+202C), skipping actual whitespace so `.strip()`
  still owns that job. 3 new watcher tests + 2 new sanitizer tests (31 total).
- Fourth round of fixes, closing a previously-known gap (2026-12-02): `service.write_tags` now
  writes `musicbrainz_trackid`/`musicbrainz_albumid` when the match found one (frequently absent
  — not every recording/release exists in MusicBrainz — and simply omitted, same as any other
  missing tag field, not cleared). FLAC/OGG/Opus already accept arbitrary Vorbis comment keys;
  MP3 and M4A needed `EasyID3.RegisterTXXXKey`/`EasyMP4Tags.RegisterFreeformKey` registered in
  `service.py` so they use the same TXXX/freeform-atom mappings Picard does (so other taggers
  and players recognize them). Confirmed WAVE/AIFF never get an easy tag wrapper at all from
  mutagen regardless of field — a pre-existing limitation predating this change, not fixed here.
- Fifth round, review UI + matching improvements (2026-12-02): when every external lookup fails
  and tags are unreliable, `matcher.gather_candidates` now also folds in a `"filename"` candidate
  parsed from the artist/title pattern in the filename itself (stripping bracketed junk like
  `(Official Video)`), ranked above the bare tags-only fallback. iTunes/Deezer candidates now
  carry `cover_url`. `GET /importer/status` reports `acoustid_enabled` so the frontend can warn
  when AcoustID isn't configured. The `/importer` review page now shows a current-vs-proposed
  tag comparison table (via the new `existing_tags` field on `PendingImportOut`), cover art
  preview, a candidate picker when a file matched more than one source, and a manual tag-edit
  form that overrides the chosen candidate before accept. `/code-review` on this diff then
  caught and fixed 6 issues: `_tags_only_candidate` was scoring any tag (even a bare `date`) as
  confidence 0.1, letting it outrank a genuinely useful filename guess — now gated on an actual
  title/artist; `_BRACKETED_JUNK` didn't pair bracket types, so mixed groups like
  `(Live [2020])` left a stray `)` in the parsed title — now each bracket type is matched by its
  own alternative; `_filename_candidate` re-parsed the filename it had already parsed earlier in
  `gather_candidates`, now reused; `service._to_out` was doing a blocking tag-file read for
  every historical pending row on every 5s frontend poll — now skipped for rows no longer
  `needs_review`; the frontend's `CoverArt` never reset its broken-image flag when switching
  candidates, so a bad cover on one candidate permanently hid a good one on another — now reset
  on `url` change; and the manual-edit form's `buildOverride` only sent non-empty fields, so
  clearing a field to remove it was silently dropped in favor of the candidate's original value
  — now every field is sent explicitly (`null` when blanked). 2 new regression tests added for
  the confidence and bracket fixes (41 total).

**Next step**: continue improving `importer` based on real-world testing, before moving on
to `tag_editor`. The user is exercising it by hand (real downloads, real metadata, real
Navidrome instance) and reporting back what breaks or feels wrong — matching accuracy, the
album-fit heuristic, the review UI, edge cases the synthetic end-to-end test didn't cover,
etc. Treat whatever they report as the actual backlog for this module rather than guessing at
polish up front.

`tag_editor` is still the module after that (see previous note: it's the more central
consumer of `core.pid.check_pid_impact`, since moving an existing library track is exactly the
retag-or-move-not-both scenario `docs/navidrome-pid.md` warns about), but don't start it until
the importer round of fixes is done.

**Note for future sessions**: commit after each working increment. This file is the resume
point after a break or a usage-limit cutoff — update the section above as modules get built.
