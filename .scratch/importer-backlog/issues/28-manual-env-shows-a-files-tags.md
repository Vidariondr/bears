# 28: `scripts/manual-env tags FILE`: show a file's tags as Bears reads them

**What's wrong:** Manual test cases about tags (the PID check above all) need to show what a
file holds: the MusicBrainz recording id, release track id, release id, disc, track. There's no
command for it. Issue 22's manual test used an untracked helper written on the spot
(`.manual-env/rtid`), and the regression case "AcoustID Candidate keeps its release when
MusicBrainz is busy" falls back to `ffprobe`, whose tag names differ per format.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

From the retro on issue 22 (2026-12-18).

Proposal: `scripts/manual-env tags FILE` prints `bears.core.tags.read_tags(FILE)` (the
`TrackTags` field names, so the output matches the Details tab and the docs). Running Bears code
from the host needs `nix develop -c env PYTHONPATH=backend uv run python` (CLAUDE.md). Read-only:
setting or clearing tags for a case stays ad hoc.

- [ ] `scripts/manual-env tags FILE` prints every `TrackTags` field of the file, set or not
- [ ] An unreadable file (WAV, not audio) gives a one-line error, not a traceback
- [ ] `scripts/manual-env help` lists it; the regression case using `ffprobe` in
      `docs/manual-test-cases.md` uses it instead

## Comments

> *From the retro on issue 19 (2026-12-18):* issue 19's manual test needed this. A false fail
> ("there is no year") took about eight ad-hoc calls to explain: a home-made mutagen script for the
> file's raw tags, then Navidrome login and `/api/song` to see that it kept the year and showed
> the file's full date. The `manual-test` skill now checks expected Navidrome values against
> Navidrome's API when writing cases, which this would make one command.
