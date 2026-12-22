# 02: Opening a Playlist shows its tracks, with the ones in the Library marked

**What to build:** clicking a card opens the Playlist page: "← Discovery", the cover grid,
series name, a date title, "50 tracks · 12 in Library", then the track table. Each row shows its
cover thumbnail, title, artist, album and length. A track in the Library shows "In Library". The
cards on the home gain "· N in Library". Spec: `.scratch/discovery/spec.md` ("In Library",
"Card"). Layout: variant A's Playlist page.

**Blocked by:** 01

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] The Playlist page has its own URL (`/discovery/playlists/:id`), so Back and reload work.
      Opening it marks the Playlist opened.
- [x] In Library is decided by recording MBID against `LibraryTrack.musicbrainz_trackid` first,
      otherwise by artist + title normalised as `core/library/grouping._normalised`. It's
      computed on read, so a track Accepted later shows In Library on the next load. Tests
      include near-misses that must not match: "Song" vs "Song (Live)", "Song" vs
      "Song (Remix)", same title by another artist. They also cover a match on MBID despite
      a differently spelled title.
- [x] Discovery reads the core Library tables only (no import from `modules/library`), and
      works with `BEARS_MODULE_LIBRARY_ENABLED=false`.
- [x] Cover thumbnails use the Cover Art Archive URL from `caa_release_mbid` + `caa_id`. A
      track without one shows the no-cover placeholder (`CoverArt`).
- [x] Smoke: open a Playlist from the fake data; one track seeded into the Library shows In
      Library, and the card count agrees.
