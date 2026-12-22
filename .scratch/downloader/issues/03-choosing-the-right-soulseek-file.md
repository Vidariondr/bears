# 03: Choosing the right Soulseek file

**What to build:** Soulseek picks the right song in the quality the user wants: cleaner searches,
near-miss versions ruled out, a quality range set in Settings, and a sensible ranking. Spec:
`.scratch/downloader/spec.md` ("Soulseek search and choice").

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Search text drops "feat."/"ft."/"featuring" credits and bracketed or dashed suffixes. If no
      file qualifies, one more search with the title alone, before the request runs out.
- [ ] A file is ruled out when its name carries a near-miss word (live, remix, instrumental,
      acoustic, karaoke, cover, edit) that the requested title doesn't contain.
- [ ] The brief lists, and tests cover, near-misses that must not match next to cases that must:
      "Hey (Live)" for "Hey"; "Song Two" for "Song"; "Vol. 1" for "Vol. 2"; "Hyperballad (Brodsky
      Quartet)" for "Hyperballad"; and must-match: "07 - Hey.flac", "Pixies - Hey [2004
      remaster].mp3" for "Hey", "Remix" for a title that is itself "… (Remix)". The first step
      of the work: run the rule against real slskd results for 3 `test_music/` tracks and quote
      the hits and misses under `## Comments`. If a real result breaks a listed case (a right
      file ruled out, a wrong one let in) and no small rule change fixes it, stop and set the
      status to `needs-info` with the evidence.
- [ ] Quality scale (best first): FLAC 24-bit, FLAC 16-bit, other lossless, MP3 320, MP3 V0,
      AAC/Opus/Vorbis ≥ 256 kbps, MP3 256, ≥ 192 kbps, anything lower. A file's place comes from
      slskd's search response (extension, bit rate, bit depth, VBR); unknown quality goes to the
      lowest rung of its kind.
- [ ] Settings: quality floor and ceiling (two points on the scale; defaults ceiling FLAC 16-bit,
      floor MP3 V0; the floor can't be above the ceiling). Files outside the range are ignored.
- [ ] Ranking among qualifying files: higher quality; then the same peer and folder as an earlier
      request of the same album (same album key, or same artist + album text for Discovery); then
      a free upload slot; then upload speed; then length closer to the duration.
- [ ] Tests at the seam with recorded slskd search responses: each rule above, the floor/ceiling
      settings and their validation, the title-only retry, the same-album tiebreak.
