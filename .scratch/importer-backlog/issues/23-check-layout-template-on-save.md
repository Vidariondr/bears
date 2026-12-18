# 23: Check the library layout template when it's saved

**What's wrong:** Settings accepts any library layout template. `set_setting` only checks keys
with fixed choices (`CHOICES` in `core/settings_store.py`), so a typo (`{albm}`), a stray brace
(`{title`) or a folder above the library (`../x/{title}.{ext}`) saves as "Saved", and the user
first hears about it when Accept is refused. Since housekeeping 02, that refusal is a plain 400
("The library layout in Settings can't place this track…"); before, two of those templates gave
a 500.

The Settings page already expects a save-time check: the smoke check fakes a 422 with "Unknown
field {albm} in the layout template" on save (`tests/smoke/checks_app.py`, `SAVE_FAILURE`) and
the page shows the API's detail. The backend never sends one.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

- [ ] Saving `library.layout_template` renders it against sample tags (every field
  `layout_tags` provides) with `render_library_path`; an `UnusableLayoutError` refuses the save
  with a plain message naming what's wrong (an unknown field by name, an unclosed brace, a
  folder outside the library), and the template is unchanged
- [ ] Fields `layout_tags` provides but the template doesn't use stay allowed
- [ ] The Accept-time 400 stays, for a template saved before this check existed

## Comments

Found in the retro after housekeeping 02: narrowing `except ValueError` in the importer router
turned a malformed template into a 500, caught only by the spec review.
