# 15: The album table (read-only Library screen)

**What to build:** The Library page: one album table with search, filter chips, an artist strip,
albums expanding in place to their tracks, the Scattered flag, and the Rescan control with the
first-scan banner and last-scan summary. Read-only.

**Blocked by:** 13 (Core Library tables and the incremental Library scan)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: `.scratch/library/spec.md` stories 1–8, 10–11. Decisions: ticket 06 (variant D, points
1–3, 6), ticket 09 point 7 (artist filter), ticket 10 points 1, 7, 12. Prototype: branch
`prototype/library-screens`, `/tag-editor?variant=D` in `pnpm dev` (layout reference only).

## Agent Brief

**Summary:** Build the Library screen's album table and album expansion against new read-only
`/api/library` endpoints.

**Desired behavior:**
- **Columns**: cover (embedded or Folder cover of the album's first track; placeholder if none),
  album, album artist, year, tracks (plain count until issue 17 adds `12/14`), Release source
  (blank until 17), flags (Scattered; Pending move from issue 19).
- **Search** box over album, artist and track titles (server-side).
- **Filter chips with counts**: Scattered now; Has Missing tracks, No Release linked (17), Pending
  moves (19), Release proposed (33) are added by those issues. Chips only render when their
  feature exists.
- **Artist filter**: clicking an album artist (in the table or a track row) filters to albums where
  that name is the album artist **or** a track artist (whole name after Navidrome's split rules,
  `settings.navidrome_artist_split`), and shows a strip: name, album count, track count, clear
  button. Actions on the strip come later (26).
- **Expanding a row** shows the album in place: album actions bar (empty for now), a Scattered note
  listing the folders, and the tracklist (disc, track number, title, artist, length, format). On a
  Scattered album each track row shows its folder.
- **Scale**: tens of thousands of tracks: the album list is paged or virtualised server-side
  (sorted by album artist, then year, then album); tracks load when an album expands.
- **Rescan**: a "Rescan" button with "Full rescan" as a secondary choice; while scanning it shows
  "Scanning…" and is disabled. Next to it the last-scan summary: "Last scanned 14:02 · 3 added,
  1 removed, 2 changed, 1 unreadable"; "unreadable" expands to the paths.
- **First scan**: until the first scan completes, a banner "Reading your library: 12,340 / 30,112
  files"; albums appear as they are read (poll).
- **Empty library**: a plain empty state naming the music folder.
- **Small screens**: below `md` (768px, where the side rail becomes the top bar), the table shows
  cover, album with album artist under it, and tracks; the other columns are hidden.
- Colors from the named tokens in `frontend/src/index.css` only (pre-commit enforces it).

**Key interfaces:** `GET /api/library/albums?q=&artist=&filter=&cursor=`,
`GET /api/library/albums/{id}` (with tracks), `GET /api/library/albums/{id}/cover`.

**Acceptance criteria:**
- [ ] HTTP-seam tests: list with paging, search hits a track title, artist filter matches a track
      artist ("X feat. Y" → Y), Scattered filter and folders, album detail tracks in disc/track
      order
- [ ] The smoke check opens the Library with seeded files, expands an album, and has no console
      errors
- [ ] Frontend pure-logic helpers (if any, e.g. summary text) have `*.test.ts` tests
- [ ] The full pre-commit hook passes

**Out of scope:** playback (16), Release links and Missing tracks (17), the track modal and every
edit (20+).
