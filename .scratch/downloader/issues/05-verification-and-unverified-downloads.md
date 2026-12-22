# 05: Verification and Unverified downloads

**What to build:** every Soulseek file is checked by its audio (AcoustID) before it reaches the
importer. A file that isn't confirmed becomes an Unverified download under Needs you, which the
user can Let through or Discard, while Bears keeps trying other files. Spec:
`.scratch/downloader/spec.md` ("Verification"); glossary: Verification, Unverified download, Let
through, Discard.

**Blocked by:** 04

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] After a transfer, fingerprint the file (fpcalc, injectable as the importer's AcoustID
      source does it) and look it up through the core AcoustID client.
- [x] Confirmed when any returned recording has the request's recording MBID, or matches its
      artist and title by `same_track`. Confirmed files go to the import folder as in ticket 02.
      Tests include the user's "Without You" case: different MBIDs, same artist + title →
      confirmed.
- [x] Not confirmed: "another recording" (AcoustID returned recordings; keep the best one's
      artist – title to show) or "unknown" (none). The file stays in the downloads folder as an
      Unverified download, the attempt is recorded, and the request moves on to its next attempt
      (ticket 04's machinery).
- [x] Needs you shows a request as soon as it has an Unverified download, with file name,
      quality, peer, and what AcoustID heard or that it didn't know the recording.
- [x] Let through moves that file to the import folder, `record_arrival`, stops any remaining
      tries, and ends the request. Discard deletes the file at once.
- [x] When a request ends any way (confirmed file, Let through, cancel, failure), its leftover
      Unverified downloads are deleted. A request whose Soulseek tries run out with Unverified
      downloads left (and no further source yet) stays under Needs you until the user Lets one
      through or Discards them all; discarding the last one fails it.
- [x] No AcoustID key: no Verification, every Soulseek file is sent; Settings' Downloader section
      warns that downloads aren't checked.
- [x] Nav badge on Downloader with the needs-you count.
- [x] Tests at the seam (AcoustID via `http_wire`, recorded responses): confirmed by MBID, by
      artist + title, another recording, unknown, no key; Let through mid-tries stops them;
      Discard; leftovers deleted on each ending; running out with Unverified downloads left.
- [x] `docs/manual-test-cases.md`: an Unverified download let through.

## Comments

- 2026-12-22 (implementer): built. Deviations: (1) a request whose sources all ran out with
  Unverified downloads left waits in a new state `ran-out` (holds no slot; its `error` keeps the
  sources' reasons for when the last Discard fails it); the spec's state list has no such state.
  (2) "Matches its artist and title" accepts the whole AcoustID credit or any one credited
  artist ("Avicii" for "Avicii feat. Sandro Cavazza"), and folds MusicBrainz's dashes ("a‐ha",
  U+2010) to "-" before `match_key`: the recorded "Take On Me" lookup spells it that way while
  ListenBrainz/tags use "a-ha". (3) A fingerprint or lookup failure counts as "unknown" (the
  file waits for the user rather than going through unchecked). AcoustID replies recorded
  2026-12-22 from `test_music/` (`tests/fixtures/http/acoustid/README.md`).
- Review fix (2026-12-22): Let through on a request cancelled at that moment answers 409 "This
  download has already ended." and deletes the file (it used to send it as an ordinary Incoming
  track). An Unverified download found while the request ends (Let through, Cancel) is deleted
  at once instead of being kept on a finished request.
