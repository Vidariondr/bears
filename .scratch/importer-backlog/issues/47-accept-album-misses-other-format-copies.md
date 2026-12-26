# 47: Accept album's library check misses a copy of the same track in another format

**What's wanted:** before Accept album, the library check (`album_accept._planned`) only flags a
file whose library path already holds a track (`library_path_for`). Single-track Accept also
finds the same track in another format (`service._duplicated_track`, `service.py:600`), so an
Incoming album can add `03 - Debaser.flac` beside an existing `03 - Debaser.mp3` without a word.
The album-review spec asks only for the path check ("every file whose library path already
holds a track"); found by the album-review code review on 2026-12-26.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage
