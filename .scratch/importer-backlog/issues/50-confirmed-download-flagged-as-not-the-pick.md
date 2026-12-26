# 50: A download the downloader confirmed is flagged as not the Discovery pick

**What's wrong:** a track picked in Discovery (Dua Lipa, "Don't Start Now") was downloaded from
Soulseek and went straight to the importer as confirmed (no Unverified stop), and the review page
then said "This doesn't sound like the recording you picked in Discovery." The user asks why it
went through at all. The two checks of the same file disagree, so one of them is wrong.

The two rules, as they stand:

- The downloader's Verification (`backend/bears/modules/downloader/verification.py:1-9`): "It's
  confirmed when any recording AcoustID returns has the request's recording MBID, or the
  request's artist and title (by `same_track`'s `match_key`, compared on their own: the user's
  "Without You" has one MBID in the file and another in ListenBrainz)."
- The importer's note (`backend/bears/modules/importer/picked_recording.py`, `picked_first`):
  warns when the `acoustid+musicbrainz` Candidates' `musicbrainz_trackid`s don't include the
  picked recording id; no artist + title fallback, and only the recordings that became Candidates.

Either can explain it: (a) the request's recording id from ListenBrainz isn't the one AcoustID
links (confirmed by artist + title, flagged by id), or (b) AcoustID's answer listed *Don't Start
Now* too but the importer kept only *Blow Your Mind* as a Candidate. AcoustID does link the two:
`track/list_by_mbid` for `6090c671-606f-4704-85c6-8a0c33763a3d` (*Don’t Start Now*, the file's
own `musicbrainz_trackid`) and for `026fa041-3917-4c73-9079-ed16e36f20f8` (*Blow Your Mind
(Mwah)*, the importer's AcoustID Candidate) both list AcoustID track
`742b6fae-8e50-4c9d-9a28-5b609274894e` (2026-12-26). The request's recording id was lost in the
reset; reproduce with the regression case to tell (a) from (b). Open: which rule is right, and
whether a file AcoustID links to the pick as well as another recording should count as the pick.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

## Found at /manual-test

Commit tested: `6927003` (branch `backlog-run`). Case "Downloader: a track picked in Discovery
arrives with its recording first" (issue 40):

> Expected: the first Candidate is the picked track [...] If the download turned out to be
> another song (AcoustID hears something else), the picked track is not first and a note under
> the actions says "This doesn't sound like the recording you picked in Discovery."

Result: pass. The user's note:

> Why did the file go through to the importer if it doesn't sound like the one I picked in
> Discovery?

and, asked whether it was the file they let through in the Unverified case (request 4, South
Arcade): "That's not what happened. I didn't let through the Dua Lipa track (dont start now, i
think was the title)".

Evidence (`.manual-env/runs/01/`, saved by the reset after the run): the Incoming track
`/data/import/02 - Don’t Start Now.flac`, `review_warnings: ["This doesn't sound like the
recording you picked in Discovery."]`, Candidates `acoustid+musicbrainz` *Blow Your Mind (Mwah)*
(`026fa041-…`), `itunes` and `deezer` *Don't Start Now*, `tags-only` *Don’t Start Now*
(`6090c671-…`, release `9b26ee89-…`, *Future Nostalgia*). The log has it from
`POST /api/discovery/playlists/2/downloads` with no `let-through` for its request (the only
`let-through` is request 4's).

Regression case: "Downloader: a confirmed Discovery pick isn't flagged".
