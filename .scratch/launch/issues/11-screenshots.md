# 11: Screenshot seeding

**What to build:** A script that seeds a fake library (made-up artists, generated plain covers) and
an Incoming album, then takes three images with `scripts/screenshot`: Incoming album review,
Library, Discovery. Stored in `docs/images/`; light and dark versions of the hero image only. The
maintainer's real library is never used. From [What does the README tell a stranger?](../../going-public/issues/12-readme-for-strangers.md).

**Blocked by:** 02

**Status:** resolved (implemented 2026-12-28; manual check pending)

**Category:** enhancement

## Comments

Built 2026-12-28: `scripts/readme-screenshots` (`backend/bears/tests/smoke/showcase.py`) seeds six
made-up library albums (one with a Missing track), the Incoming album "Wren Hollow - Fieldnotes"
and two single tracks, plus fake ListenBrainz Playlists, runs the real app offline on its own
fakes (`showcase_server.py`), and writes `docs/images/incoming-album-{light,dark}.png` (the
hero: the album panel opened), `library.png` (Paper Lanterns opened) and `discovery.png` (the
newest Weekly Exploration's Playlist page). `scripts/screenshot` gained `--dark` and `--click`.
Manual check: run it, and look at the four images.
