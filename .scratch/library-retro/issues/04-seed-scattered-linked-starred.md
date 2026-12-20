# 04: Seed a Scattered album, a linked album and album stars

**Status:** resolved (2026-12-20)

**Blocked by:** None

From the Library build's retro (2026-12-19). Gather, the Library Candidate and requested files
(Library tickets 25, 29, 31) aren't in the smoke check because its data has none of what they
need, and `/manual-test` had to star albums by hand through the Subsonic API.
- `backend/bears/tests/smoke/scenario.py`: add a Scattered album (two folders) and an album
  whose files carry `fake_releases.MBID` (`tests/smoke/fake_releases.py` answers MusicBrainz
  offline), then smoke checks for Gather and for a Library Candidate on an Incoming track.
- `scripts/manual-env` seed (`backend/bears/tests/manual_env/`): star the seeded albums in
  Navidrome and add a Scattered album, so the Library cases in `docs/manual-test-cases.md` need
  no hand-made API calls.

The user offers part of their real music library for automated or manual testing: ask them
for it if real files would make the seed more representative.

## Comments

**2026-12-20, done.** `scenario.py` seeds Drift Unit's *Two Rooms* (Scattered: two sibling
folders) and Signal Path's *Carrier Waves*, whose file carries its own `LINKED_MBID`, not
`fake_releases.MBID`: Find Release's Write Release to files puts `MBID` on *Hum*'s files, which
would have merged the two albums. `fake_releases.py` answers its lookup with one Missing track,
*Carrier Two*, and the Incoming `Signal Path - Carrier Two.mp3` carries that recording id. New
smoke checks: `library gather` (preview, Gather, Undo) and `importer library candidate` (the
tags link shows the Missing track; the Incoming track's first Candidate is "Into Carrier Waves
(your Library)", "Fills track 2"). A Release's tracklist is only fetched when its album is
opened, so that check opens it first. `seed-navidrome` now also stars every seeded album. The
manual-env seed is the smoke scenario's, so it has both albums too; the linked album's Release
only answers with `--offline`. Didn't use real music: the Gather and the link need exact
folders and ids, which generated tones give.

Also fixed: the Gather result said "Gathered 1 tracks".
