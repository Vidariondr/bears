# 25: Replace warned that favorites would be lost, but Navidrome kept them

**What's wrong:** Replacing a library track, Bears said "Replacing it makes Navidrome treat it as
a new track, so its favorites, ratings and playlist entries will be lost." After confirming and
Navidrome's rescan, the track was still a favorite and still in the playlist. Either the warning
is wrong about this edit, or its wording promises more than Bears knows.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Found by hand at `fa8dc51` (issue 22's manual test, case 2), in the manual test environment.

Steps: Accept **E** (`audio 0001.mp3`) from its AcoustID Candidate; make it a favorite and add it
to "Bears manual test" in Navidrome. Copy the library file back into the import folder
(`.manual-env/import/gymnopedie copy.mp3`), open it, take the AcoustID Candidate (lands on the
library file), change nothing, Replace.

Expected (as the case was written): Bears says the PID is safe; after the Replace and rescan the
track is still a favorite and in the playlist.

User's note:

> Bears says "This track is already in your library at /data/library/Kevin MacLeod/Pretentious
> Game OST/00 - Gymnopedie No 1.mp3 Replacing it makes Navidrome treat it as a new track, so its
> favorites, ratings and playlist entries will be lost." But the favorite and playlist survived
> after accept. But it said it's safe after I cp'd again for issue 3.

What the agent found in the manual environment's database (`.manual-env/bears/bears.db`):

- The first Accept of E wrote no `musicbrainz_albumid`. Its AcoustID Candidate had none, because
  the MusicBrainz follow-up lookup answered 503 (container log: `MusicBrainz lookup failed for
  5b9b9d94-…: Server error '503 Service Temporarily Unavailable'`). That's issue 16's symptom,
  noted there.
- The copy's AcoustID Candidate had the release id `4ec4805d-…`. So the Replace **added** a
  `musicbrainz_albumid`, which is the album PID's priority field. Under Bears' model, that changes
  the album PID, and through `albumid` the track PID (no release track id, so the fallback
  applies). That is why the warning appeared. On the second copy the file already had the release
  id, so nothing changed and Bears said safe, which is correct.
- Navidrome still kept the favorite and the playlist entry.

Questions for triage:
- Does Navidrome actually change the PID here? Bears' own `docs/navidrome-pid.md` says "When a PID
  does change via a normal rescan, Navidrome generally carries over stars, ratings, playlists, and
  play counts to the new PID automatically". If that holds, "will be lost" overstates the risk of
  any PID change in a scan that doesn't also move the file. If it doesn't hold, what kept this
  favorite? Check against Navidrome 0.65's scanner (how it matches a changed file at the same path)
  before changing the wording or the model.
- The standing regression case "PID-impact warning protects the seeded favorite" expects the
  favorite to be gone after a PID-changing Replace. It hasn't been checked since the disc field
  turned out not to exist (issue 26).

- [ ] What Navidrome 0.65 does with stars and playlist entries when a file at the same path gets
      a new PID on rescan, with the evidence quoted
- [ ] The Replace warning says what actually happens

## Comments

> *From manual testing (issue 18, commit `52d727b`),
> regression case "Already in library → Replace" (open The Oscillators –
> Pure Tone; expected: Bears says it's already in the library and offers Replace; Replace keeps
> one file). Still seen. User's note (feels wrong):*
> "True, it replaces it, and fav surivives, but the warning it gives is wrong. "Replacing it makes Navidrome treat it as a new track, so its favorites, ratings and playlist entries will be lost.""
