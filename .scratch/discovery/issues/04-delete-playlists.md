# 04: Delete a Playlist, or a row's opened ones

**What to build:** a Playlist the user has gone through can be deleted: from the card (✕ on
hover), from the Playlist page ("Delete playlist"), or a whole row's opened ones ("Delete opened
(N)"). Each asks first and can't be undone. A deleted Playlist doesn't come back on the next
check. Spec: `.scratch/discovery/spec.md` ("Delete is permanent").

**Blocked by:** 01

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] Delete removes the Playlist and its tracks and remembers its MBID. A later
      `discovery.refresh` that still sees it in ListenBrainz's list skips it (test).
- [x] Download requests made from a deleted Playlist go on unchanged (test, once issue 06 is in;
      until then, a note in the code where 06 will hook in is enough).
- [x] The confirm names what goes ("Delete Weekly Exploration, week of Dec 21? This can't be
      undone." / "Delete 3 opened Daily Jams playlists? …"). "Delete opened" shows only when
      the row has opened Playlists.
- [x] Deleting from the Playlist page returns to the home.
- [x] Smoke: delete one card, then "Delete opened" on a row; reload; they stay gone.
