# 12: Rename the tag_editor module to library

**What to build:** The empty `tag_editor` module becomes `library`: package, enable flag, router
prefix, frontend route, nav label, smoke check and docs. No behaviour beyond the stub page.

**Blocked by:** None

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: `.scratch/library/spec.md` (Implementation Decisions, first bullet).

## Agent Brief

**Summary:** Rename the `tag_editor` stub to `library` everywhere, so every later Library issue
builds on the final names.

**Current behavior:** Every place that names the module today (grep on 2026-12-18):

- `backend/bears/modules/tag_editor/` (`router.py`: `APIRouter(prefix="/api/tag-editor", tags=["tag-editor"])`,
  status endpoint returns `{"module": "tag_editor", "status": "ok"}`; `README.md`; empty
  `service.py`, `models.py`)
- `backend/bears/config.py:46` `module_tag_editor_enabled: bool = True`
- `backend/bears/main.py:20,47` import and mount behind that flag
- `frontend/src/app/modules.ts`: `ModuleKey` includes `'tag-editor'`; entry
  `{ key: 'tag-editor', label: 'Tag Editor', path: '/tag-editor' }`
- `frontend/src/app/App.tsx:6,18` `TagEditorPage`, route `/tag-editor`
- `frontend/src/app/NavIcon.tsx:15` icon keyed `'tag-editor'`
- `frontend/src/modules/tag-editor/index.tsx` (`apiPath="tag-editor"`)
- `backend/bears/tests/smoke/checks_app.py:14` `PAGES = (..., "tag-editor", ...)`
- Docs: `CLAUDE.md` (module list line 23, "Current state" section), `docs/architecture.md`
  (lines 7, 29), `docs/navidrome-pid.md:115` ("Rule for `importer` and `tag_editor`"),
  `backend/bears/modules/audio_editor/README.md:4`, `backend/bears/modules/importer/README.md:69`

**Desired behavior:**
- Package `backend/bears/modules/library/`, flag `module_library_enabled`
  (`BEARS_MODULE_LIBRARY_ENABLED`), router prefix `/api/library` (tag `library`), status endpoint
  `{"module": "library", ...}`.
- Frontend: `frontend/src/modules/library/`, route `/library`, nav label "Library", module key
  `library`. The nav icon may stay the same drawing under the new key, or become a shelf/records
  glyph using existing color tokens only.
- Smoke check visits `library` instead of `tag-editor`.
- Docs name the module `library` (in `CLAUDE.md`, drop "(`tag_editor`, renamed `library` by the
  first issue)" from the Next step). The module's `README.md` describes it as the Library
  (GLOSSARY.md) and its prefix.
- `.scratch/` and `.claude/worktrees/` files are not rewritten (history).

**Key interfaces:** `Settings.module_library_enabled`; `ModuleKey` union in `modules.ts`.

**Acceptance criteria:**
- [ ] `grep -rn 'tag_editor\|tag-editor\|TagEditor' backend frontend/src docs CLAUDE.md` finds
      nothing (outside `.scratch/` and `.claude/`)
- [ ] `GET /api/library/status` answers; `GET /api/tag-editor/status` is 404
- [ ] `BEARS_MODULE_LIBRARY_ENABLED=false` unmounts the router and hides the nav entry, as the other
      module flags do
- [ ] The smoke check loads `/library` without console errors
- [ ] The full pre-commit hook passes

**Out of scope:** any Library behaviour (issue 13 onwards).
