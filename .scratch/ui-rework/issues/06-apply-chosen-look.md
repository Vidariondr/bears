# 06: Apply the chosen look app-wide

**What to build:** the look chosen in 05 becomes the only look, applied everywhere: the app frame (navigation, Settings link, theme control), the Settings page, the 4 stub module pages and the importer. The other looks and the `?look=` switch are deleted. CLAUDE.md's "Brown/yellow bear-with-headphones theme" line describes the new theme, and `importer-backlog/09` is resolved, pointing to this spec. See `docs/specs/ui-rework.md`.

**Blocked by:** 05 (and the user's choice recorded there)

**Status:** resolved

- [x] Only the chosen look exists in the code; `?look=` has no effect
- [x] Settings and every stub module page use the chosen look in both themes
- [x] CLAUDE.md's theme line is updated
- [x] `importer-backlog/09` is marked resolved, pointing to `docs/specs/ui-rework.md`
- [x] `uv run pytest` still passes (backend untouched)
- [x] Screenshots in light and dark, desktop and narrow, show no regressions; no console errors
- [x] `pnpm lint` and `pnpm build` pass

## Comments

- 2026-12-14: Done. `rail` is the only shell (`frontend/src/app/Shell.tsx`, icons in `app/NavIcon.tsx`); its font and spacing moved into `index.css`'s `@theme`. Deleted `app/looks/`, the `?look=` switch, the `data-look` attribute, the `bears.look` storage key and the Archivo / IBM Plex fonts (lockfile updated). Settings is a Library panel (label and help on the left, template input and its fields on the right, Save in a footer); the 4 stub pages show their description and a "Not built yet" placeholder with the bear mark and a backend status pill. Checked against a scratch copy of the seed: every importer flow (select/switch tracks and Candidates, play, manual search, manual edit, Accept, Replace anyway, Reject, Undo from the modal, WAV, Rescan; Retry with a mocked error row) with no console errors besides the expected 409s and never more than one player; the theme check (incl. no first-paint flash on a production build); `?look=` gives the same page and writes nothing to storage; every page light/dark at 1440px and 390px with no horizontal scroll.
