# 24: Write Release to files

**What to build:** On a hand-linked MusicBrainz album, "Write Release to files" writes
`musicbrainz_albumid` and each matched track's release track id into the files, as an album-wide
edit with the PID warning.

**Blocked by:** 18 (Link Release by hand), 22 (Edit album)

**Category:** enhancement

**Status:** resolved (implemented 2026-12-19)

See spec: story 18. Decisions: ticket 02 point 2, ticket 03 point 5 ("writes ids only, never album
name or year").

## Agent Brief

**Summary:** An album-wide id-only edit through the engine.

**Desired behavior:**
- Offered only for albums with a hand link to a MusicBrainz Release (Deezer ids aren't written;
  tag-linked albums already have it).
- Writes `musicbrainz_albumid` on every track, and `musicbrainz_releasetrackid` on each track the
  matcher (issue 17) paired with a release track. Nothing else changes.
- Preview: "the album's star moves to the new album" (the album PID becomes the release id),
  tracks whose track PID changes (the release track id becomes their priority field), tracks not
  matched (get only the album id). No path change (ids aren't in the default layout template; if
  the user's template uses them, the engine handles the move).
- After it, the link's origin becomes `tags`.
- One Undo entry.

**Acceptance criteria:**
- [ ] HTTP-seam test: after writing, files carry both ids, the link origin is `tags`, Undo
      removes them
- [ ] Manual test step: star the album in Navidrome before, write, rescan, record where the star
      went (`scripts/manual-env navidrome`). Expected: on the new album id
- [ ] The full pre-commit hook passes
