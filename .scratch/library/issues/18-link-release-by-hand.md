# 18: Link Release by hand, and Unlink

**What to build:** "Find Release" on an unlinked album opens a dialog that searches MusicBrainz and
Deezer, ranks results by fit, and previews each result's tracklist next to the album's tracks; a
release URL/id can be pasted instead. "Unlink" removes a hand link.

**Blocked by:** 17 (Release links, cached tracklists and Missing tracks)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: stories 13–15. Decisions: ticket 02 points 2–5, ticket 11 point 6 (no Undo, Unlink).

## Agent Brief

**Summary:** The by-hand linking flow, stored as a database-only link.

**Desired behavior:**
- **Search**: fielded album artist + album queries: MusicBrainz `search_releases` (exists) with a
  Lucene query on `artist:` and `release:`; Deezer `search_album` with `artist:"…" album:"…"`. The
  user can edit the query. iTunes is never offered.
- **Ranking**: fit of track count to the album's file count (a Release with at least as many
  tracks first), then date vs the files' year, then Official status. Each result: title, artist,
  date, country/format (MusicBrainz), track count, source.
- **Preview**: selecting a result fetches its tracklist (issue 17's clients) and shows it next to
  the album's tracks with the matcher's pairing and the Missing tracks it would add.
- **Paste**: a MusicBrainz release URL/MBID or a Deezer album URL/id links directly after the same
  preview.
- **Link** stores a link with origin `hand` and caches its tracklist. No file is written, no PID
  prompt (ticket 02 point 2). Not offered on an album whose files carry `musicbrainz_albumid`
  (tags win; the Release line says "from the files' tags").
- **Unlink** on a hand-linked album removes the link and its cached tracklist; Missing tracks go
  away. Not an edit in the edit history (no Undo).
- Search calls run inside `http.user_waiting()` so they go ahead of background work and give up
  after its budget with "MusicBrainz is busy, try again".

**Key interfaces:** `POST /api/library/albums/{id}/release-search`, `.../release-preview`,
`PUT /api/library/albums/{id}/release`, `DELETE /api/library/albums/{id}/release`.

**Acceptance criteria:**
- [x] Wire-faked tests: search builds fielded queries for both sources; ranking puts the
      fitting track count first; pasted MB and Deezer URLs parse; link + unlink round trip
- [x] Linking a tag-linked album is refused
- [x] Smoke check: open Find Release on a seeded unlinked album with fake sources, link one, see
      Missing rows
- [x] The full pre-commit hook passes

**Out of scope:** Write Release to files (24), Link all (33).
