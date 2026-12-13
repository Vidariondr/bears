# 01: Core tags module and PID fix

**What to build:** A single core module that owns an audio file's tags in one vocabulary: reading them (including `musicbrainz_trackid` / `musicbrainz_albumid`), writing them (including the ID3 TXXX / MP4 freeform registration the importer does today), and computing the Navidrome PID verdict for a proposed tag set against a file's current tags using the configured PID expression. Accept switches over to it, and the three hand-written field-name translations in the importer (matcher's tag read, service's write mapping, accept's "proposed" dict) go away. The visible result: re-importing over an existing library file now gets a correct PID verdict — a changed MusicBrainz track ID is flagged, a harmless title change on a MusicBrainz-tagged file is not blocked.

This is the prefactor for the rest of the rework and for the future tag editor (which must reuse it, not copy the importer — module boundary rule). See spec: `.scratch/importer-ui-rework/spec.md`, slice 1.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Tiny silent audio fixtures (FLAC, MP3, M4A, OGG; ~1–2 KB each) generated once with ffmpeg and committed; tests don't need ffmpeg to run
- [ ] Core tags module tested against real fixture files in every supported container: read, write, round-trip of MusicBrainz IDs
- [ ] PID regression test: existing library file with a MusicBrainz track ID; proposed change of that ID → flagged; proposed title-only change → not flagged (default PID expression)
- [ ] WAVE/AIFF limitation surfaces as an explicit error, not a silent no-op
- [ ] Importer matcher and Accept use the core module; no importer code maps tag field names by hand any more
- [ ] Existing importer tests that stub tag read/write with fake bytes move onto the real fixtures where they touch tags
- [ ] Core module imports nothing from `modules/*`
- [ ] `uv run pytest` green
