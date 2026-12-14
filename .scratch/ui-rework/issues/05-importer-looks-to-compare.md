# 05: Importer looks to compare

**What to build:** 2–3 looks of the importer, switchable in the running app with a `?look=` URL parameter, so the user can compare them on their real Incoming tracks. All start from the "quiet, dense workbench" direction and share the tokens, theme control, bear mark and importer layout. They differ only in navigation (a left sidebar with the bear mark, the 5 modules, then Settings and the theme control at the bottom, vs a slim top bar), spacing density and font. Fonts are bundled through `@fontsource` npm packages (no CDN). The importer's empty state ("nothing waiting for review") gets the bear mark. Use the `frontend-design` skill. See `../spec.md`.

**Blocked by:** 02, 03, 04

**Status:** ready-for-agent

- [ ] Each look can be reached with `?look=<name>`, and the default without the parameter is one of them
- [ ] At least one look uses a left sidebar and at least one a slim top bar
- [ ] Fonts load with no requests to third-party hosts
- [ ] The empty state shows the bear mark
- [ ] Screenshots of every look in light and dark, desktop and narrow, are shown to the user
- [ ] The user's choice (or mix) is recorded under `## Comments` in this file
- [ ] Screenshots in light and dark, desktop and narrow, show no regressions; no console errors
- [ ] `pnpm lint` and `pnpm build` pass
