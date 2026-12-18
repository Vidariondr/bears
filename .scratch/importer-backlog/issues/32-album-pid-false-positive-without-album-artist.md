# 32: Replace warns the album changes when only a missing album artist gets filled in

**What's wrong:** Replacing a library file that has no album artist with one that has it (the
Candidate's album artist equals the track artist) makes Bears say the album's identity changes
in Navidrome. Navidrome kept the album's id: with no album artist tag, it uses the track artist
for `albumartistid`, so the album PID's fallback didn't change.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Found while implementing issue 25, in the manual test environment (`--offline`, Navidrome
0.65.0), on the standing case "Already in library → Replace" (open **The Oscillators – Pure
Tone**, Replace, nothing changed).

The library file's tags (`scripts/manual-env tags`): `artist The Oscillators`, `album_artist -`,
no MusicBrainz ids. The Candidate adds `album_artist The Oscillators`. Bears' check:

```
"pid_changes":true,"album_pid_changes":true,
"pid_reason":"track PID: priority field 'musicbrainz_trackid' is absent, so the PID falls back
to ['albumid'], which this edit changes; album PID: priority field 'musicbrainz_albumid' is
absent, so the PID falls back to ['albumartistid'], which this edit changes"
```

`scripts/manual-env navidrome` before, and `--rescan` after the forced Replace: album
`3mGsDh6sMG88hd21qasIei` (Waveforms) both times; Pure Tone's PID `5G88dWWtFD6jGAzex5q3fq` both
times. So neither PID changed, and the warning the user sees ("changes its album's identity in
Navidrome: if the album has other tracks, it splits in two…") is wrong for this case.

Where: `bears.core.tags._pid_view` maps `albumartistid` to `TrackTags.album_artist` alone, so
`None` -> `"The Oscillators"` counts as a change. Navidrome's fallback to the track artist (and
any "Various Artists" rule for compilations) should be checked in its source
(`model/metadata/map_participants.go`) before modelling it.

- [ ] Replacing a file without an album artist by one whose album artist is the track artist
      gives `album_pid_changes: false`, with the Navidrome source quoted for the fallback
- [ ] "Already in library → Replace" (`docs/manual-test-cases.md`) says the Replace is safe
