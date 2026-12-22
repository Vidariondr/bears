# 03: Choosing the right Soulseek file

**What to build:** Soulseek picks the right song in the quality the user wants: cleaner searches,
near-miss versions ruled out, a quality range set in Settings, and a sensible ranking. Spec:
`.scratch/downloader/spec.md` ("Soulseek search and choice").

**Blocked by:** 02

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] Search text drops "feat."/"ft."/"featuring" credits and bracketed or dashed suffixes. If no
      file qualifies, one more search with the title alone, before the request runs out.
- [x] A file is ruled out when its name carries a near-miss word (live, remix, instrumental,
      acoustic, karaoke, cover, edit) that the requested title doesn't contain.
- [x] The brief lists, and tests cover, near-misses that must not match next to cases that must:
      "Hey (Live)" for "Hey"; "Song Two" for "Song"; "Vol. 1" for "Vol. 2"; "Hyperballad (Brodsky
      Quartet)" for "Hyperballad"; and must-match: "07 - Hey.flac", "Pixies - Hey [2004
      remaster].mp3" for "Hey", "Remix" for a title that is itself "… (Remix)". The first step
      of the work: run the rule against real slskd results for 3 `test_music/` tracks and quote
      the hits and misses under `## Comments`. If a real result breaks a listed case (a right
      file ruled out, a wrong one let in) and no small rule change fixes it, stop and set the
      status to `needs-info` with the evidence.
- [x] Quality scale (best first): FLAC 24-bit, FLAC 16-bit, other lossless, MP3 320, MP3 V0,
      AAC/Opus/Vorbis ≥ 256 kbps, MP3 256, ≥ 192 kbps, anything lower. A file's place comes from
      slskd's search response (extension, bit rate, bit depth, VBR); unknown quality goes to the
      lowest rung of its kind.
- [x] Settings: quality floor and ceiling (two points on the scale; defaults ceiling FLAC 16-bit,
      floor MP3 V0; the floor can't be above the ceiling). Files outside the range are ignored.
- [x] Ranking among qualifying files: higher quality; then the same peer and folder as an earlier
      request of the same album (same album key, or same artist + album text for Discovery); then
      a free upload slot; then upload speed; then length closer to the duration.
- [x] Tests at the seam with recorded slskd search responses: each rule above, the floor/ceiling
      settings and their validation, the title-only retry, the same-album tiebreak.

## Comments

**2026-12-22, the rule against real slskd results** (slskd 0.26.2 behind the VPN, the throwaway
account; searches only). Three `test_music/` tracks, searched as the rule would. Counts are
distinct file names within ±10 s of the track; the trimmed responses are in
`tests/fixtures/http/slskd/search_responses_{akon_bananza,i_wanna_love_you,hello,adele_hello}.json`.

1. **Akon – "Bananza (Belly Dancer)"** (240 s, album Trouble). Search "Akon Bananza": 250
   responses, 707 files. 87 names let in, 160 files qualify with the default range. Hits
   include `03 - Bananza (Belly Dancer)`, `Akon - Trouble - 03 - Bananza (Belly Dancer)`,
   `103-akon-belly_dancer_(bananza)` (the swapped alternate title counts, since its words are
   all the title's), `cd2-07-akon-bananza-chr`, `02 - Belly Dancer (Bananza) (Dirty)`,
   `Akon - Trouble - 01-03 - Bananza (Belly Dancer) (2004)`. Ruled out, rightly: `(Instrumental)`,
   `[DJ Shaan VIP Remix]`, `(Dor Halevi Remix) [www.dj-promo.org]`, `(PO Clean Edit)`,
   `(Nice & Chill Edit)`, `(Dvj Marcos Cabrera Xtendz)` (an extended mix only 9 s longer),
   `Belly Dancer (Bananza)[Remix] - Akon - Trouble (Deluxe Edition) (Disc 2)`, the mashups
   ("Beenie Man vs Akon - King Of The Dancehall (… 'Bananza (Belly Dancer)' Blend)"), and
   `(Clean)` versions (censored: on purpose). Right files still ruled out: `AKON - BELLY DANCE
   (BANANZA)` (a typo), `01-akon-bananza_(produced_by_timbaland)-bms`. No wrong file let in
   that I could tell; `03 - Bananza (Belly Dancer) (12 Version)` is let in (a 12" mix, but
   within 10 s).
2. **Akon, Snoop Dogg – "I Wanna Love You (remix)"** (278 s). Search "Akon, Snoop Dogg I Wanna
   Love You": 200 responses, 642 files. 9 names let in, all the Tego Calderón remix:
   `21 - Akon ft. Snoop Dogg & Tego Calderón - I Wanna Love You (remix)`,
   `21-akon-i_wanna_love_you_(remix)_(with_snoop_dogg_and_tego_calderon)`,
   `Akon; Snoop Dogg; Tego Calderón - 21 - I Wanna Love You - Remix`. Ruled out: `[Karaoke]`,
   `(Mh Short Edit)`, `(X-MiX Remix)`, `(Mega Kutz)`, `100bpm`, and the original
   `008.Akon ft. Snoop Dogg - I Wanna Love You`: within 10 s once, and one copy has no length.
3. **Adele – "Hello"** (296 s). Search "Adele Hello": **no responses at all**, twice
   (`Completed, TimedOut`); the Soulseek server answers some artists with nothing. The
   title-only retry ("Hello": 250 responses, 7564 files) is what finds it: 14 files qualify,
   all Adele's (`Adele - 25 - 01 - Hello`, `01 - Hello` in `Music\Adele\25\`, `0101 Hello`).

**Small rule changes the evidence asked for** (none of the listed cases broke):
- The listed cases alone let wrong files in, so the name rule is stricter than "contains
  every word": some stretch of the name between dashes must hold the cleaned title's words and
  nothing but the title's (bracketed ones too), the artist's, the album's, numbers and a few
  harmless words (remaster(ed), explicit, dirty, album, single, original, version, mix, mono,
  stereo, deluxe, edition, bonus, track, disc, cd, digital, flac, mp3, kbps, hq). Credits
  (feat./ft./featuring/(with …)), web addresses and @tags are left out first. That's what keeps
  out "Song Two", "Hyperballad (Brodsky Quartet)" and "(Dvj Marcos Cabrera Xtendz)", while
  "07 - Hey", "Pixies - Hey [2004 remaster]" and "…- 03 - Bananza (Belly Dancer) @carepear" match.
- Near-miss words work both ways: a title that has one ("(remix)") wants a file that has it.
  Without it the original "008.Akon ft. Snoop Dogg - I Wanna Love You" (no length) qualified
  for the remix.
- The artist's words must be in the file's path (folders count). A no-op for the first search
  (Soulseek only answers paths with every search word), but the title-only "Hello" let in
  Klaypex's "Klaypex - Ready to Go - 03 - Hello" and Eldredge Jackson's "04 - Hello" (293 s).
- Underscores count as spaces (scene names: `i_wanna_love_you_(remix)_(with_snoop_dogg…)`).
- Known gap: digits are always allowed, so "Song 2" would match "Song" (and "Vol. 1" is only
  kept out because "2" is missing). Length usually separates them.
