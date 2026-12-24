# 02: Search Deezer for tracks from the Discovery home

**What to build:** a **Search** box at the top of the Discovery home ("Search artists, albums,
tracks", a Search button). Enter or the button searches Deezer; the results take the place of
the Playlist shelves, and clearing the box or Back brings the shelves back. This ticket shows
the **Tracks** group only, read-only: 8 rows in the Playlist row style (01), "Show more" for the
rest, each marked "In Library" when the Library has it, each playable as Deezer's 30-second
preview. Spec: `.scratch/discovery-search/spec.md` (Decisions, Layout "Results", Deezer facts).
Layout: variant A of the prototype (branch `prototype/discovery-search`, commit `2b720aa`,
`/discovery?variant=A&q=pixies`); rewrite, don't copy.

**Blocked by:** 01

**Status:** resolved (implemented 2026-12-24; manual check pending)

- [x] The query lives in the URL, so Back and reload show the same results. Searching happens on
      Enter or the button only, never as you type. Nothing is stored: no table, no history.
- [x] The search box stays at the top of every Search page and holds the current query. It
      shows with or without a ListenBrainz username (the "add your username" empty state
      only replaces the shelves).
- [x] Deezer is called by the backend through `bears.core.http` (`GET /search/track?q=`), never
      from the browser. Results carry what a row needs: Deezer id, title, artist (name, id),
      album (title, id, cover), duration in seconds.
- [x] In Library: by normalised artist + title only (`core/library/same_track.match_key`, read
      from the core Library tables, as `in_library.py` does), with the Playlist near-misses
      that must not match ("Song" vs "Song (Live)", "Song (Remix)", same title by another
      artist) in the tests. Works with `BEARS_MODULE_LIBRARY_ENABLED=false`.
- [x] Preview: an In Library row plays its Library file through Discovery's existing endpoint;
      any other row plays Deezer's clip, fetched by Deezer track id at play time
      (`GET /track/{id}`), never stored (signed URLs expire). Still one player.
- [x] No hits at all: "Nothing found for 'xyz'." Deezer unreachable or answering an error:
      "Couldn't reach Deezer" with **Try again** in place of results.
- [x] No ticks or Download bar in this ticket (03 adds them).
- [x] Tests: Deezer responses recorded into `tests/fixtures/http/`, faked with
      `tests/http_wire.py`; a `-m live` check for `/search/track` and `/track/{id}`.
- [x] Smoke: the smoke server gets a fake Deezer; search, see Tracks with one In Library row,
      play a preview (one player), clear the box and see the shelves again, and the
      "Couldn't reach Deezer" state.
- [x] "Search" is a UI label; "Download request" stays out of the copy
      (`scripts/check-glossary-copy`).
