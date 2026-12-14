# 11: Automated browser smoke check for the importer UI

**What to build:** a browser check that runs automatically (not by hand) against the importer
review UI and fails loudly on the kind of breakage unit tests and `pnpm build` don't catch. This
is the check that would have caught the duplicate React key bug (two audio players after
switching Incoming tracks).

Split out of issue 10 when that was dropped; it no longer has a scripted test environment to run
against, so this issue has to provide whatever app + data it needs itself.

**Blocked by:** 06

**Category:** enhancement

**Status:** needs-triage

- [ ] Loads `/importer` with at least two Incoming tracks present
- [ ] Switches between two Incoming tracks
- [ ] Fails on any browser console error, or on more than one audio player on the page
- [ ] Runs automatically

Open questions (settle in triage):

- **When it runs**: pre-commit, pre-push, or a separate command run on a schedule. Pre-commit
  needs it fast and dependency-free.
- **What it runs against**: a backend started by the check itself with a temp import folder,
  library and database seeded with a few generated audio files (ffmpeg sine tones, tagged via
  `core.tags`) — no Navidrome, no network matching — vs. something heavier.
- **Tooling**: Playwright (Python via uv, or Node via pnpm). On NixOS the browser must come from
  nixpkgs (`playwright-driver.browsers` in the flake) with the package version pinned to match.

## Comments

- 2026-12-14: Starting point: the scripts in `.scratch/importer-backlog/smoke-check-reference/` (see its README). That run showed online matching drifts and the error state can't be reached for real, so a deterministic check probably needs a fake metadata provider. That suggests issue 06 (one Candidate-source interface with a fake) should come first. Settle this in triage.
- 2026-12-14: Test data: generate synthetic audio with ffmpeg (sine tones with made-up tags), never real recordings. The user's `test_import/` and `test_lib/` are copyrighted and must stay out of git, and they don't cover every case anyway. The generator should cover: tagged mp3 and flac tracks, an untagged junk filename, a WAV (Accept hidden), very long artist/title names, a copy of a track already in the seeded library (already-in-library / Replace anyway), and one that adds to an Existing album. Together with a fake metadata provider (see the note above), no match and error can then happen for real, with no faking. The ffmpeg invocations used in ui-rework are in `smoke-check-reference/README.md`.
