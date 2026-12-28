# 53: Accept deletes library files outright: a same-format Replace and a Chosen cover's old Folder covers

**Status:** needs-triage

**Category:** bug

**What to build:** Library edits never delete a library file outright: what they take out goes
to the set-aside area (`core/library_edits/set_aside.py`, kept `KEEP_DAYS` = 7 for Undo). The
Importer's Accept doesn't hold to that in two places:

- **Replace of the same format.** `modules/importer/service.py` `_library_target`: a duplicate
  Library Candidate goes to `present.with_suffix(source_path.suffix)`; when that is the present
  file's own path, `replaces` is None. `accept_into_library` then does
  `atomic_move(source_path, target.path)`, an `os.replace` over the library file
  (`core/files.py`), and only `target.replaces` (another format) is moved aside. So an MP3
  replacing an MP3 destroys the old file, after the confirmation, with no way back.
- **A Chosen cover in file mode.** `core/covers.py` `replace_folder_cover` unlinks every other
  Folder cover file in the album folder (`folder.webp`, `Front.png`, an old `cover.jpg`).
  Called from `_apply_album_cover` and `_apply_folder_cover` on Accept into an Existing album's
  folder, so a library album's own cover files go for good. The Library's Change cover sets
  them aside instead (`core/library_edits/engine.py`).

Found while checking the README's "What Bears will never do to your library" lines (launch 12):
the fourth, "It doesn't delete library files outright. Removing one sets it aside where you can
get it back, and a Trim can be undone", is false because of these, so it was dropped from the
README. Fixing both (set the replaced file and the old covers aside, as the Library does)
would let the line come back, saying how long set-aside files are kept (7 days).
