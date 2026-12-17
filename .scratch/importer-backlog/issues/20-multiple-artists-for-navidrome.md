# 20: Multiple artists aren't tagged so Navidrome can tell them apart

**What's wrong:** Bears writes a single `artist` (and `albumartist`) string, so Navidrome
has to guess how to split it into separate artists. It may cut a name with a slash in it (K/DA,
AC/DC) into two artists, and it can't split "A, B" or "A & B" into two. Navidrome takes the
multi-valued `ARTISTS`/`ALBUMARTISTS` tags as given when they are present, but Bears never
writes them. Any the download brought along stay in the file (issue 19), even when they
disagree with the artist Bears wrote.

**Blocked by:** None

**Status:** needs-triage

Evidence (2026-12-17): Navidrome 0.65.0 (`deluan/navidrome:latest`, the image in
`docker-compose.yml`). Its built-in tag mappings, read from the binary:

```
# Applies to single valued ARTIST and ALBUMARTIST tags. Won't be applied if the tag is multivalued or the multivalued
# versions are available (ARTISTS and ALBUMARTISTS)
artists:
  split: [" / ", " feat. ", " feat ", " ft. ", " ft ", "; "]
...
  artists:
    aliases: [ txxx:artists, artists, ----:com.apple.itunes:artists, wm/artists ]
```

So by default "K/DA" (no spaces) stays one artist, but "A / B" and "A feat. B" split, while
"A, B" and "A & B" don't. Writing `ARTISTS` (ID3 `TXXX:ARTISTS`, Vorbis `ARTISTS`, MP4
`----:com.apple.iTunes:ARTISTS`) bypasses the guessing entirely. MusicBrainz already lists
each credited artist separately (`artist-credit[]`, with `joinphrase`), so an
AcoustID/MusicBrainz Candidate can fill it exactly. iTunes and Deezer give a single string
(Deezer also has `contributors`).

Open questions for triage:
- Where do the separate artists come from for each Candidate source, and what does the Tag
  editor in the review page show and let you edit (one field, or a list)?
- Keep `artist` as the display string ("A feat. B", from MusicBrainz's join phrases) and add
  `artists` as the list? That is Picard's convention.
- Navidrome's PID uses `artist`/`albumartist` (`docs/navidrome-pid.md`); check whether its
  artist IDs come from `ARTISTS` when it is present, since that changes `check_pid_impact`.

- [ ] A track credited to two artists shows as two separate artists in Navidrome, each with
      their own artist page
- [ ] A name with a slash (K/DA) shows as one artist in Navidrome
- [ ] A leftover `ARTISTS` tag from the download never contradicts the artist Bears wrote

## Comments

> *From manual testing (issue 14), user's note after the round:*
> "it should make sure that mulitple artists are handled so navidrome understands them and
> handles K/DA as one aritst, etc."
