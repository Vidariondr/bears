# 05: An album linked by its tags shows no Missing tracks until it's opened

**What's wrong:** an album whose files carry a MusicBrainz Album Id is linked to that Release
by its tags (`origin: "tags"`), but its tracklist is only fetched the first time something asks
for it: expanding the album's row (`GET /api/library/albums/{id}/release`, `load_tracklist` in
`backend/bears/core/library/releases.py:197`). Until then its `release_track_count` and
`missing_count` are null (`recount` stores NULL when nothing is cached), so:

- the album table shows a plain track count instead of "2/11",
- the **Missing** filter chip (`missing_count > 0`, `backend/bears/modules/library/service.py:281`)
  leaves the album out,
- no Incoming track gets a Library Candidate for it (`library_candidates` reads only cached
  tracklists), so a Missing track arriving in the import folder isn't offered as filling it.

A Picard-tagged library links almost every album by its tags (95% of `test_music/` has
MusicBrainz ids), so in practice the Missing filter and Library Candidates only work for albums
the user has already opened. The old manual-env seed hid this: its linked album was linked by
hand, which caches the tracklist at once.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Found while building `.scratch/manual-env-real-music/` ticket 03 (2026-12-21), on the seeded
Adele *21* (2 of its 11 tracks) and the Incoming `11 - Someone Like You.flac`:

```
$ curl -s localhost:8100/api/library/albums        # right after scripts/manual-env reset
{"id":3,"album":"21",...,"release_track_count":null,"missing_count":null,...}
$ scripts/manual-env pending 'Someone'
  0  acoustid+musicbrainz  Someone Like You  Adele  21  Adele  11  768bc7f7-...   (no library Candidate)
$ curl -s localhost:8100/api/library/albums/3/release   # what expanding the row does
{...,"matched":2,"total":11,...,"origin":"tags"}
$ curl -s localhost:8100/api/library/albums
{"id":3,"album":"21",...,"release_track_count":11,"missing_count":9,...}
$ scripts/manual-env pending 'Someone'
  0  library               Someone Like You  Adele  21  Adele  11  3b7ac2ca-...
```

Open question for triage: fetch every tags-linked album's tracklist in the background after a
scan (rate-limited like Link all), or say in the table that the count isn't known yet.
