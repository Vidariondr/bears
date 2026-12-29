# 09: Bears starts with its state folder inside the library, so set-aside files reach Navidrome

**Status:** ready-for-agent

**Category:** bug

**What to build:** Found at importer-backlog 53's triage (2026-12-29, `4b3b85c`). Files a
Library edit (and, once 53 lands, Accept) takes out of the music folder go to the set-aside
area, `<state_dir>/set-aside` (`core/library_edits/set_aside.py`, kept `KEEP_DAYS` = 7), where
`state_dir` is the folder of `BEARS_DB_PATH` (`config.py`: "Bears' data folder: the database's
folder"). The default (`/app/state`, its own mount in `docker-compose.yml`) keeps it away from
the music, and `config.py` says so ("Deliberately outside the import/library mounts"), but
nothing enforces it: `check_environment` checks required settings, `BEARS_DISABLED_MODULES` and
unknown/removed names only.

With `BEARS_DB_PATH=/data/library/.bears/bears.db`:

- set-aside audio sits inside Navidrome's music folder, so Navidrome indexes it as a second copy
  of the track (a duplicate, until the purge drops it and Navidrome marks it missing);
- set-aside Folder covers sit in a folder Navidrome scans;
- the Library's own scan would find them too.

Inside `BEARS_IMPORT_DIR`, set-aside audio would be picked up by the watcher and come back as
Incoming tracks. Inside `BEARS_DOWNLOADS_DIR` (slskd's folder) it would be mixed with downloads.

Proposed: `check_environment` refuses start, in plain words, when `state_dir` is the same as or
inside `library_dir`, `import_dir` or `downloads_dir` (compared after resolving), naming both
settings and what to set. The reverse (a music folder inside the state folder) is harmless for
set-aside and needs no check. `scripts/dev`'s `.dev-data/{library,import,downloads,state}`
layout passes. `docs/install.md`'s `/app/state` row could say it must stay outside the music
folders.

Decided (maintainer, 2026-12-29): refuse. Bears isn't deployed anywhere yet, so no existing
install can be stopped by it after an upgrade, and the CHANGELOG needn't warn of it.

**Blocked by:** None
