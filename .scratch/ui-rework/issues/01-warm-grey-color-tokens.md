# 01: Warm-grey color tokens

**What to build:** the whole app uses one set of named color tokens (surface, raised, fg, muted, line, accent and the text color on top of it, danger, warning, success), each with a light and a dark value, defined once in the global stylesheet. The backgrounds become warm greys (close to Tailwind's `stone`), yellow is used only as the accent (primary button, selected item, focus rings, seekbar), and body text stays neutral. Light/dark still follows the OS (the toggle comes in 02). Every component moves onto the tokens in this one ticket. See `docs/specs/ui-rework.md`.

**Blocked by:** None (can start immediately)

**Status:** resolved

- [x] No `bear-brown-*` / `bear-yellow-*` classes or per-component `dark:` variants remain, and the old palette is removed from the stylesheet
- [x] No brown anywhere in the interface; yellow appears only on accent elements
- [x] Error, warning and success messages use the danger/warning/success tokens and are readable in both themes
- [x] Visible accent-colored focus rings on buttons, inputs and list items
- [x] Screenshots in light and dark, desktop and narrow, show no regressions; no console errors
- [x] `pnpm lint` and `pnpm build` pass
