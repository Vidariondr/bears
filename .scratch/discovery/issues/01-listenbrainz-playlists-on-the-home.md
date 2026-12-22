# 01: ListenBrainz Playlists show as rows of cards on Discovery

**What to build:** Settings gets a ListenBrainz username. Bears checks ListenBrainz once a day
and on a Refresh button. It stores each new Weekly Exploration, Weekly Jams and Daily Jams
Playlist with its tracks, and keeps them all. Discovery's home shows one row per series, newest
card first: a 2×2 cover grid (the bear mark when fewer than 4 covers), the date, "N tracks", and
a "New" mark until the Playlist is first opened. With no username, the page shows the empty
state. Spec: `.scratch/discovery/spec.md` ("ListenBrainz facts", "Decisions": username, three
series, history, New mark, card, empty state). Layout: prototype variant A's home
(`prototype/discovery-ui`, `VariantA.tsx`).

**Blocked by:** None (can start immediately)

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] A ListenBrainz username field in Settings, saved in `Setting`.
- [x] A `discovery.refresh` job lists `/1/user/{user}/playlists/createdfor` and keeps entries
      whose `source_patch` is `weekly-exploration`, `weekly-jams` or `daily-jams`. It fetches
      `/1/playlist/{mbid}` only for Playlists not stored yet, and stores the Playlist (MBID,
      series, `date`) and its tracks in order (title, artist credit, album, duration in seconds,
      recording MBID, `caa_release_mbid`, `caa_id`). A Playlist already stored is never
      fetched again. `top-discoveries-of-2025`, `lb-radio` and entries with no `source_patch`
      are skipped.
- [x] The job runs at startup and daily after that, and on `POST /api/discovery/refresh` (the
      Refresh button). A ListenBrainz error leaves the stored Playlists as they are and shows
      a one-line notice on the page. Changing the username starts a check.
- [x] `GET /api/discovery/rows` returns the series rows with their Playlists, newest first.
      Opening a Playlist (issue 02) records it as opened, which clears "New".
- [x] The home matches variant A: page title, Refresh, one section per series with its name
      and a one-line blurb, cards that scroll sideways, and the empty state with no username.
- [x] Tests (http_wire, with the fixtures recorded from the spec's sample responses):
      classification by `source_patch`; a second check stores no duplicates; an error keeps
      what's stored. `-m live` checks for both endpoints. Smoke: the fake ListenBrainz's
      Playlists render as rows of cards.
