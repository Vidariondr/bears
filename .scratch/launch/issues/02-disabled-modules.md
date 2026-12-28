# 02: `BEARS_DISABLED_MODULES` replaces the module flags

**What to build:** One comma-separated `BEARS_DISABLED_MODULES` (empty default) replaces the five
`module_<name>_enabled` settings (`backend/bears/config.py`, read in `backend/bears/main.py:83-107`).
Names `discovery`, `downloader`, `importer`, `library`, `audio_editor` become public: a future
module rename keeps the old name working here. An unknown name refuses start.

A disabled module loses its page and nav entry, its routes 404, its jobs and timers don't run; its
data is untouched so re-enabling resumes. With `downloader` disabled the Download buttons in Library
and Discovery disappear; with `importer` disabled the Downloads page says downloads stay in the
import folder. Any combination is allowed, all five included. The old flags go on slice 01's
removed-names list.

**Decided in:** [Which settings are Bears's public configuration?](../../going-public/issues/13-configuration-surface.md).

**Acceptance:** a test per knock-on effect; the smoke check passes with every module disabled.

**Blocked by:** 01

**Status:** resolved (implemented 2026-12-28; manual check pending)

**Category:** enhancement
