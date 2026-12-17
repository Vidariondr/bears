# 19: Accept keeps the download's leftover tags (e.g. its source URL)

**What's wrong:** Accept writes only the nine fields Bears models (title, artist, album, album
artist, track, disc, year, MusicBrainz track/album id) and leaves every other tag in the file as
it came. In Navidrome the accepted track then shows the comment the download site put there,
"URL: http://freemusicarchive.org/…". `bears.core.tags.write_tags` says so in its docstring:
"fields it leaves as None are left untouched in the file", and it never removes a frame.

**Blocked by:** None

**Status:** needs-triage

Seen 2026-12-17, manual test environment, commit `d9e137c`. Tags (besides the modelled ones) in
the seeded recordings, read with mutagen from `.manual-env/cache/`:

- D, C (Komiku): `COMM::eng = "URL: http://freemusicarchive.org/music/Komiku/…"`, `TCON = Folk`
- A, B (Nine Inch Nails): `COMM::eng = "URL: http://freemusicarchive.org/…"`,
  `TCOP = "Attribution-Noncommercial-Share Alike 3.0 …"`, `TCON`, B also `TBPM` and `USLT`
  (lyrics)
- E (Gymnopedie): `TSSE = Logic Pro 9.1.3`, `COMM:iTunNORM`/`COMM:iTunSMPB`, `TCOM = Erik Satie`,
  `TCON`, `TKEY`, `TBPM`

Related: a field the chosen Candidate leaves blank also keeps the file's old value (e.g. issue
18's missing track number and year keep whatever the download had), and a leftover
`TXXX:ARTISTS` would override Bears' artist in Navidrome (issue 20).

Open questions for triage:
- Clear everything except what Bears writes, or keep an allowlist? Some leftovers are probably
  wanted: composer, genre, lyrics, BPM/key, copyright/licence. Comments, URLs (`COMM`, `WXXX`,
  `W***`), encoder (`TSSE`), iTunes loudness (`iTunNORM`, which disagrees with Bears' ReplayGain)
  and other tools' IDs probably not.
- Should the review page show what will be removed (a "Removed" row in the Details tab)?
- Embedded cover art is handled by the Cover art mode, and ReplayGain is written after the tags,
  so neither must be cleared by this.
- PID rule: removing tags that aren't in Navidrome's PID expressions doesn't change the PID, but
  `check_pid_impact` should still see the final tags.

- [ ] An accepted track has no download comment/URL tags (D: no "URL: http://freemusicarchive…")
- [ ] The tags triage decides to keep survive Accept; the cover and ReplayGain tags are unaffected

## Comments

> *From manual testing (issue 14), user's note after the round:*
> "the tags aren't cleared before the accept. When I go to navidrome, I get the URL from where
> the mp3 was downloaded, which I don't want."
