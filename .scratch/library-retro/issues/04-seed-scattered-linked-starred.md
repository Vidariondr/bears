# 04: Seed a Scattered album, a linked album and album stars

**Status:** ready-for-agent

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
