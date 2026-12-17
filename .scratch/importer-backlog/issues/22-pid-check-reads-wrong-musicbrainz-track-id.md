# 22: The PID check treats the recording id as Navidrome's `musicbrainz_trackid`

**What's wrong:** Navidrome's default track PID is
`musicbrainz_trackid|albumid,discnumber,tracknumber,title`, and in Navidrome 0.65 its field
`musicbrainz_trackid` is the MusicBrainz **release track** id. Bears writes the **recording**
id (what Picard calls "MusicBrainz Track Id": ID3 `TXXX:MusicBrainz Track Id`, Vorbis
`musicbrainz_trackid`), which Navidrome reads as `musicbrainz_recordingid`, not used in the PID.
`bears.core.tags` maps the PID field `musicbrainz_trackid` to that recording id (`_PID_FIELDS`).

So for a track that has a recording id but no release track id (any track Bears tagged from an
AcoustID/MusicBrainz Candidate, now that issue 14 makes those appear), `pid_impact` thinks the
PID's priority field is present and says editing the title, track or disc number leaves the PID
alone. Navidrome actually falls back to `albumid,discnumber,tracknumber,title`, so the PID
changes and Bears never warns: the case the Navidrome PID rule (CLAUDE.md) exists to catch. The
reverse holds too: Bears reports that changing the recording id changes the PID when it doesn't.

**Blocked by:** None

**Status:** needs-triage

Evidence (2026-12-17): Navidrome 0.65.0's built-in tag mappings, read from the
`deluan/navidrome:latest` binary (excerpt and extraction steps in `docs/navidrome-tags.md`):

```yaml
  musicbrainz_recordingid:
    aliases: [ ufid:http://musicbrainz.org, musicbrainz_trackid, musicbrainz track id, ----:com.apple.itunes:musicbrainz track id, musicbrainz/track id ]
  musicbrainz_trackid:
    aliases: [txxx:musicbrainz release track id, musicbrainz_releasetrackid, ----:com.apple.itunes:musicbrainz release track id, musicbrainz/release track id]
```

Not yet seen in a running Navidrome. To confirm: in the manual test environment, Accept E from
its AcoustID Candidate, then change its title in a tag editor and rescan; if the track loses its
favorite/playlist entry, the PID changed although `pid_impact` said it wouldn't.

Open questions for triage:
- Fix only the mapping (PID `musicbrainz_trackid` ← a release track id Bears reads but never
  writes today), or also write the release track id, which the MusicBrainz release lookup can
  supply (`inc=media`, see issue 18)? Writing it would itself change the PID of a track that has
  none yet.
- `docs/navidrome-pid.md` should say which tag feeds each PID field; it now points at
  `docs/navidrome-tags.md`.

- [ ] `pid_impact` reads Navidrome's `musicbrainz_trackid` from the release track id tag, not the
      recording id
- [ ] A track with only a recording id: editing its title is reported as changing the PID
- [ ] A test pins both cases

## Comments

> *Found while writing `docs/navidrome-tags.md` (retro on issue 14, 2026-12-17).*
