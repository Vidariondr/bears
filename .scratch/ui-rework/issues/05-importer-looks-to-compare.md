# 05: Importer looks to compare

**What to build:** 2–3 looks of the importer, switchable in the running app with a `?look=` URL parameter, so the user can compare them on their real Incoming tracks. All start from the "quiet, dense workbench" direction and share the tokens, theme control, bear mark and importer layout. They differ only in navigation (a left sidebar with the bear mark, the 5 modules, then Settings and the theme control at the bottom, vs a slim top bar), spacing density and font. Fonts are bundled through `@fontsource` npm packages (no CDN). The importer's empty state ("nothing waiting for review") gets the bear mark. Use the `frontend-design` skill. See `docs/specs/ui-rework.md`.

**Blocked by:** 02, 03, 04

**Status:** resolved

- [x] Each look can be reached with `?look=<name>`, and the default without the parameter is one of them
- [x] At least one look uses a left sidebar and at least one a slim top bar
- [x] Fonts load with no requests to third-party hosts
- [x] The empty state shows the bear mark
- [x] Screenshots of every look in light and dark, desktop and narrow, are shown to the user
- [x] The user's choice (or mix) is recorded under `## Comments` in this file
- [x] Screenshots in light and dark, desktop and narrow, show no regressions; no console errors
- [x] `pnpm lint` and `pnpm build` pass

## Comments

Three looks are built, all on the same tokens, theme control, bear mark and importer layout. Pick one with `?look=<name>`. It's remembered in this browser, so it sticks while you click around; switch with another `?look=`. Without the parameter you get `console`.

- `?look=console` (default): a labelled left sidebar like a DAW's browser panel, IBM Plex Sans, normal density. On a phone it folds into a top bar with a Menu button.
- `?look=crate`: one slim top bar and the tightest spacing, Archivo set slightly narrow, so long titles and Candidate lists fit more per line and more rows per screen. On a phone the module tabs drop to a second row.
- `?look=rail`: a narrow icon rail with small labels that gives the page nearly the whole width, Atkinson Hyperlegible Next (letterforms built to be told apart), slightly roomier. On a phone the rail becomes a bottom tab bar.

Shared fixes in every look: no horizontal page scroll at 390px; the theme control sits in the shell (an icon version in `crate` and `rail`); Incoming list status glyphs differ in shape as well as color (dot = awaiting review, ring = no match found, triangle = error, turning arc = matching); a faint record replaces the "no art" text; the detail band gets a soft shadow once stuck; the empty importer shows the bear mark.

Waiting on the user's choice (or mix) before ticket 06.
- 2026-12-14: The user picked **`rail`**. The header band that stays visible while you scroll is kept.
