# 03: Every row can play a preview

**What to build:** each track row on the Playlist page has a play button. An In Library track
plays its Library file. Any other track plays Deezer's 30-second clip, found when the button is
pressed. Spec: `.scratch/discovery/spec.md` ("Preview").

**Blocked by:** 02

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] `GET /api/discovery/tracks/{id}/audio` streams the matching Library file (Range-capable,
      like the Library's own stream endpoint) without importing `modules/library`.
- [x] `GET /api/discovery/tracks/{id}/preview` searches Deezer (`deezer.search_track`, artist +
      title) and returns the best result's `preview` URL. Best means same artist and title
      after normalising, duration within 10 s when Deezer gives one. It returns 404 when
      nothing fits. The URL is not stored (Deezer signs it and it expires). Tests list a
      near-miss that must not be picked: same title by another artist.
- [x] Playing uses the shared `FloatingPlayer`, so only one audio player exists. A track whose
      lookup found nothing shows "No preview found" in place of the button for the rest of
      the page's life.
- [x] Smoke: play an In Library track and a Deezer one (fake Deezer). Each time exactly one
      player exists, and no console errors.
