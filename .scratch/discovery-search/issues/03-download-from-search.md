# 03: Pick Search tracks to download

**What to build:** Search's track rows get the Playlist page's picking: a checkbox per row,
"Download N tracks" in the sticky bar, and the request's state on the row afterwards. Each
picked track becomes a Discovery **Download request**, which the downloader fulfils and the
importer reviews like any Incoming track. Spec: `.scratch/discovery-search/spec.md` ("The
Download request", "Track rows reuse the Playlist rows", Layout "The same song on several
rows").

**Blocked by:** 02

**Status:** resolved (implemented 2026-12-24; manual check pending)

- [x] The request is the existing Discovery kind (`download_requests.request_discovery`): no
      `track_id`, no `album_key`, `recording_id` NULL; artist, title, album and duration from
      Deezer. `album` is Deezer's album of the track on the results page (04 passes the open
      album's instead).
- [x] The browser sends Deezer track ids; the server reads each track from Deezer by id and
      makes the requests from that, so the request text is Deezer's, not the page's.
- [x] A track In Library can't be requested (the server refuses with a message for the user, as
      `NotPickable` does for Playlists); a track with an open request (requested, waiting for a
      pick, arrived) keeps it instead of getting a second one.
- [x] Rows show the request state like Playlist rows (Requested / Waiting for a pick / Waiting
      in import / Download failed, from `discovery_request_states` by artist + title), and a
      failed one can be picked again.
- [x] The same song on several rows (same normalised artist + title): ticking one disables the
      other copies' checkboxes on the page, and an open request shows on every copy.
- [x] Picking is hidden while `downloads_available(queue)` is false, as on the Playlist page.
- [x] A request made from Search shows as Requested on a Playlist row of the same song, and the
      other way round.
- [x] Smoke: with the no-op `download.request` handler, tick two tracks (one a duplicate of the
      other's song is disabled), download, see Requested on both copies.
