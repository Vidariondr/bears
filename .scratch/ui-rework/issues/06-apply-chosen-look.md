# 06: Apply the chosen look app-wide

**What to build:** the look chosen in 05 becomes the only look, applied everywhere: the app frame (navigation, Settings link, theme control), the Settings page, the 4 stub module pages and the importer. The other looks and the `?look=` switch are deleted. CLAUDE.md's "Brown/yellow bear-with-headphones theme" line describes the new theme, and `importer-backlog/09` is resolved, pointing to this spec. See `../spec.md`.

**Blocked by:** 05 (and the user's choice recorded there)

**Status:** ready-for-agent

- [ ] Only the chosen look exists in the code; `?look=` has no effect
- [ ] Settings and every stub module page use the chosen look in both themes
- [ ] CLAUDE.md's theme line is updated
- [ ] `importer-backlog/09` is marked resolved, pointing to `.scratch/ui-rework/spec.md`
- [ ] `uv run pytest` still passes (backend untouched)
- [ ] Screenshots in light and dark, desktop and narrow, show no regressions; no console errors
- [ ] `pnpm lint` and `pnpm build` pass
