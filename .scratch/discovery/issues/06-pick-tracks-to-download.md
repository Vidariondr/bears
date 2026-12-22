# 06: Tick tracks and send them to the downloader

**What to build:** once a downloader exists, the Playlist page has a checkbox per track,
"Tick all not in Library", and a sticky "Download N tracks" bar. Pressing it makes one Download
request per ticked track. Rows then show the request's state, in every Playlist that has the same
track. Without a downloader none of this shows. Spec: `.scratch/discovery/spec.md` ("Picking
only once a downloader exists", "A Discovery Download request", "Request state on rows").

**Blocked by:** 02

**Status:** resolved (implemented 2026-12-22)

- [x] `core/library/download_requests` gains a Discovery request: no `track_id` or
      `album_key`, plus a new nullable `recording_id` column and a match key (normalised
      artist + title), with an Alembic migration. The `download.request` payload keeps
      `artist`, `title`, `album`, `duration` (seconds) and `request_id`, and adds
      `recording_id`. Discovery calls the core function and does not import the downloader
      or the importer.
- [x] The importer is unchanged. A test confirms that an arrived Discovery request gives no
      requested Candidate (`requested_candidate` returns None), and that Accept and Reject
      each close it.
- [x] The Playlist API reports `downloads_available` and each track's latest request state
      (requested / arrived / failed), matched by recording MBID or the normalised key. A track
      with a requested or arrived request, or one In Library, can't be ticked. A failed one
      can be ticked again.
- [x] Ticks live on the page only. "Download N tracks" has no extra confirm and clears the
      ticks after the requests are made.
- [x] With no `download.request` handler registered: no checkboxes, no tick-all, no bar (smoke,
      default server). With a no-op handler registered in the smoke server: tick two, Download,
      both rows read "Requested", and the same track in another Playlist reads "Requested" too.
