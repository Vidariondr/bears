# 02: Light/dark toggle

**What to build:** a System / Light / Dark control in the app shell. The choice is remembered in this browser (not in the server-side settings), defaults to System (follow the OS), switches the theme instantly, and is applied before first paint so a reload never flashes the wrong theme. See `docs/specs/ui-rework.md`.

**Blocked by:** 01

**Status:** resolved

- [x] The three options switch the theme instantly; System follows the OS, including when the OS setting changes
- [x] The choice survives a reload, with no flash of the wrong theme
- [x] The app still works (falling back to System) when browser storage is unavailable
- [x] Screenshots in light and dark, desktop and narrow, show no regressions; no console errors
- [x] `pnpm lint` and `pnpm build` pass
