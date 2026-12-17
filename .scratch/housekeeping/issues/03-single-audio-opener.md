# 03: One audio-file opener in core

**What to build:** Issue 08 made `core/tags.open_audio(path, *, easy=True)` the shared way to open an audio file (with the WAVE/AIFF guard and `UnsupportedTagFormatError`). `core/covers.py:85` still has its own private `_open` with the same error message. Replace it with `open_audio` so there's a single source of truth for the next module (`tag_editor`) to copy.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `core/covers.py` has no `_open`; it calls `core.tags.open_audio`
- [ ] Cover behaviour unchanged (existing cover tests pass untouched)
