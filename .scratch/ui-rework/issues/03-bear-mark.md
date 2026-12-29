# 03: Bear mark

**What to build:** a hand-drawn SVG mark (a brown bear head with yellow headphones) replaces the 🐻🎧 emoji in the app header and Vite's default lightning-bolt favicon. It reads well at favicon size and on both light and dark backgrounds. See `docs/specs/ui-rework.md`.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] The header shows the SVG mark instead of the emoji
- [x] The browser tab shows the bear mark; Vite's default favicon is deleted
- [x] The mark is recognisable at 16px and in both themes
- [x] Screenshots in light and dark, desktop and narrow, show no regressions; no console errors
- [x] `pnpm lint` and `pnpm build` pass
