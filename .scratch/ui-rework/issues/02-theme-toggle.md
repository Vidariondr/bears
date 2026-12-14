# 02: Light/dark toggle

**What to build:** a System / Light / Dark control in the app shell. The choice is remembered in this browser (not in the server-side settings), defaults to System (follow the OS), switches the theme instantly, and is applied before first paint so a reload never flashes the wrong theme. See `../spec.md`.

**Blocked by:** 01

**Status:** ready-for-agent

- [ ] The three options switch the theme instantly; System follows the OS, including when the OS setting changes
- [ ] The choice survives a reload, with no flash of the wrong theme
- [ ] The app still works (falling back to System) when browser storage is unavailable
- [ ] Screenshots in light and dark, desktop and narrow, show no regressions; no console errors
- [ ] `pnpm lint` and `pnpm build` pass
