# 01: Discovery's track rows work for any list of tracks (prefactor)

**What to build:** the Playlist page's track table, its ticks, "Tick all not in Library",
"Clear", the sticky "Download N tracks" bar and its one preview player become pieces any
Discovery page can use with its own list of tracks, so the Search pages (02-05) reuse them
instead of copying them. The Playlist page looks and behaves exactly as it does now.
Spec: `.scratch/discovery-search/spec.md` ("Track rows reuse the Playlist rows as they are").

Today these live inside the Playlist page and are tied to it: the ticks are keyed by Playlist
id and numeric Playlist track ids, "Download" posts the ids to the Playlist's downloads
endpoint, and a preview is either the Library file or a Deezer lookup by the Playlist track's
id (the server searches Deezer by artist + title).

**Blocked by:** None (can start immediately)

**Status:** resolved (implemented 2026-12-24; manual check pending)

- [x] The row list takes its tracks, whether picking is on, and what "Download" does (a
      callback) from the page; a row's key is a string, so a Search row can be keyed by its
      Deezer id without clashing with Playlist ids.
- [x] Ticks belong to the page that holds them and reset when that page shows another list
      (today: another Playlist), as now.
- [x] The preview player plays a track from one of three sources: the Library file (In
      Library, not AIFF, as now), Deezer by Playlist track (as now), or Deezer by a Deezer track
      id (used from 02; it only needs to be expressible here). Still one `FloatingPlayer` per
      page; "No preview found" and the failed-lookup tooltip behave as now.
- [x] Optional columns, so later pages can drop them: the album column (the album page), the
      artist column (the artist page's Top songs), the cover, and a track number column.
- [x] No behaviour change on the Playlist page: existing Vitest and smoke checks pass unchanged.
- [x] Pure logic moved alongside (which tracks are pickable, the button label) keeps its Vitest
      tests.
