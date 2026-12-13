# 08: ReplayGain calculation on Accept

**What to build:** when an Incoming track is accepted, Bears calculates its ReplayGain (track gain and peak, and album gain/peak when the album is complete in the library) and writes the tags, so Navidrome and players can level volume across the library.

**Blocked by:** None (can start immediately)

**Status:** needs-triage

- [ ] Accepted tracks carry ReplayGain track tags
- [ ] Decide when album gain is (re)calculated, e.g. when a track joins an Existing album
- [ ] ReplayGain tags don't touch any Navidrome PID field (check with the PID rule)
