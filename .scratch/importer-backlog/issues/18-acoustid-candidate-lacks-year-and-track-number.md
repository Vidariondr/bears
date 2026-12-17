# 18: The AcoustID Candidate has no year or track number

**What's wrong:** when a track is identified from its audio, its AcoustID Candidate proposes
title, artist and album, but no year and no track number, so Accept leaves them blank (or keeps
whatever the file had). `AcoustidSource` builds its Candidate from AcoustID's recording and only
the release's `title` and `id` from the MusicBrainz follow-up lookup; it never reads the
release's date or the track's position.

**Blocked by:** None

**Status:** needs-triage

Seen 2026-12-17, manual test environment, commit `d9e137c`, real Candidate sources.

Evidence (2026-12-17): MusicBrainz already has the data in the follow-up lookup. For the E
recording (`5b9b9d94-82df-44c7-bfa9-9e02ee0905ca`), `inc=releases+artist-credits` returns
`releases[0].date = "2011"` (release "Pretentious Game OST"); adding `media` to `inc` returns
`releases[0].media[0].tracks[0].position = 1` with `track-count: 3`. (MusicBrainz reads the
`%2B` httpx sends in `inc` correctly: artist credits come back, so issue 14's encoding bug
doesn't apply there.)

Open question for triage: which release to take when the recording is on several (now it takes
`releases[0]`); year and track number must come from that same release.

- [ ] An AcoustID Candidate proposes the year of the release it names
- [ ] An AcoustID Candidate proposes the track number (and disc) on that release

## Comments

> *From manual testing (issue 14), regression case "Mis-tagged title is corrected on Accept",
> step: open C; expected: a Candidate titles it "Un désert"; Accept writes "Un désert". User's
> note (feels wrong):*
> "The proposed doesn't get the track number nor year from the acoustid+musicbrainz"
