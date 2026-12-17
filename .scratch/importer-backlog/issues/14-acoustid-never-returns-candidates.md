# 14: Audio identification (AcoustID) never produces a Candidate

**What's wrong:** no Incoming track ever gets an AcoustID Candidate, even when AcoustID knows the
recording. `bears.core.metadata_apis.acoustid.lookup_fingerprint` sends
`meta=recordings+releasegroups` through httpx, which encodes the `+` as `%2B`. AcoustID then
reads one unknown meta value and returns results with only an `id` and `score`, with no recordings,
so `AcoustidSource._identify` returns `[]` every time. It logs nothing, because an empty result
isn't an error.

**Blocked by:** None

**Status:** needs-triage

Evidence (2026-12-17, manual test environment, commit `dbdcad4`, real AcoustID key). The
fingerprint is from E (`audio 0001.mp3`, Kevin MacLeod – Gymnopedie No 1, all tags stripped):

- `meta=recordings+releasegroups` → `ok [(1.0, [])]`
- `meta=recordings releasegroups` (space; httpx sends `+`) →
  `ok [(1.0, [('Gymnopedie No 1', '5b9b9d94-82df-44c7-bfa9-9e02ee0905ca'), ('Gymnopédie nº 1', 'cf9d4c38-…')])]`

D (Komiku – Le Grand Village) also matches on AcoustID (score 0.998, one recording), yet it got
only its tags-only Candidate. MusicBrainz isn't a match-search source (only manual search), so for
releases that iTunes and Deezer don't have, AcoustID is the only route to a real Candidate.

The unit tests pass a fake `lookup_fingerprint`, so none of them saw the real query string.

- [ ] An Incoming track that AcoustID knows gets an AcoustID Candidate (E and D in the manual
      test environment)
- [ ] A test pins the query string actually sent (e.g. httpx `MockTransport`), not just the
      parsing of a canned response

## Comments

> *From manual testing (issue 10), regression case "Accept", step: open D, pick the MusicBrainz
> Candidate, Accept; expected: a MusicBrainz-backed Candidate. User's note:*
> "there is no musicbrainz candidate"
>
> *Regression case "Untagged: identified from the audio", step: open E; expected: an AcoustID
> Candidate names it Gymnopedie No 1 by Kevin MacLeod. User's note:*
> "no musicbrainz candidates"
>
> *2026-12-17, triage note: why automatic matching doesn't search MusicBrainz by text.* No
> recorded decision. MusicBrainz text search arrived with the review page's search box
> (`46d15ac`, 2026-12-02), when automatic matching already used AcoustID (with its MusicBrainz
> lookup) plus iTunes and Deezer, and it was never added there. Issue 06 (`b71cef7`) kept "which
> sources each one asks" unchanged. `docs/importer.md`'s "AcoustID → MusicBrainz" means that
> follow-up lookup, not a text search. Unrecorded reasons to keep the split: MusicBrainz's ~1
> request/second limit (a batch of downloads would hit the 503s issue 16 already sees) and its
> fuzzy search ranking compilations and covers above the obvious release. Reason to change it:
> releases only MusicBrainz knows (D, C). Plan: fix this issue first, re-run D and C, and add
> MusicBrainz to `match_search` only if they still lack a real Candidate, sharing one MusicBrainz
> rate limit with cover search (issue 16).
