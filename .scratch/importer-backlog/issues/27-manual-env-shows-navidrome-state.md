# 27: `scripts/manual-env navidrome`: let the agent see what Navidrome kept

**What's wrong:** Whether Bears protects Navidrome favorites (the Navidrome PID rule, CLAUDE.md)
can only be checked by a person clicking through Navidrome's UI. The agent can drive Bears
(its HTTP API) and Navidrome's scan, but can't see the result, so every PID question goes through
a `/manual-test` round. Issue 22 is resolved but still unconfirmed against Navidrome, and issue
25's open question ("does Navidrome carry a favorite over when a file at the same path gets a
new PID?") needs exactly this before/after view.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

From the retro on issue 22 (2026-12-18).

Proposal: a read-only subcommand, `scripts/manual-env navidrome`, printing for the running
environment's Navidrome:
- every track: Navidrome id, title, path (if the song id follows the track PID, a changed id
  after a rescan shows the PID changed: unverified, see below);
- the starred tracks;
- the tracks in the playlist "Bears manual test".

`backend/bears/tests/manual_env/navidrome.py` already has a Subsonic client (`Subsonic`) and the
calls the seeding uses (`getAlbumList2`/`getAlbum`, `star`, `createPlaylist`); the new command
adds `getStarred2` and `getPlaylists`/`getPlaylist`. Something to trigger a scan and wait for it
(the seeding's `startScan` + `getScanStatus` loop) makes a before/after experiment one command
each side.

Check while writing: whether the Subsonic song id changes when the PID changes (Navidrome 0.65
docs or one experiment), and quote the evidence here; if it doesn't, print what does reveal it.

- [ ] `scripts/manual-env navidrome` prints tracks (id, title, path), starred tracks and the
      playlist's tracks; fails clearly when the environment isn't running
- [ ] `scripts/manual-env help` lists it
- [ ] The `/manual-test` skill (`.claude/skills/manual-test/SKILL.md`) mentions it for PID cases

## Comments

> *From the retro on issue 19 (2026-12-18):* issue 19's manual test needed this. A false fail
> ("there is no year") took about eight ad-hoc calls to explain: a home-made mutagen script for the
> file's raw tags, then Navidrome login and `/api/song` to see that it kept the year and showed
> the file's full date. The `manual-test` skill now checks expected Navidrome values against
> Navidrome's API when writing cases, which this would make one command.
