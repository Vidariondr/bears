# 02: An Incoming album offers its Releases and shows each file on its track

**What to build:** clicking an Incoming album's heading opens the **album panel**: the band
(cover placeholder until 06, album name, album artist, "N files from `<folder>/`") and two
columns, **Release** (album Candidates, a search box) and **Tracks** (the chosen Release's
tracklist with each file placed on its track, Missing tracks greyed, a **Not on this Release**
box). Read-only in this ticket: no placing by hand, no Accept album (03). Spec:
`.scratch/album-review/spec.md` (Decisions "Matching", "Files and tracks that don't line up",
"While members are matching"; Layout "The album panel", "Artist credits"). Layout: the
prototype's `VariantA.tsx` `Panel` (branch `prototype/incoming-album`, commit `6b9273b`, `/importer?variant=D`);
rewrite, don't copy.

**Blocked by:** 01

**Status:** resolved (implemented 2026-12-25; manual check pending)

- [x] The Library's Find Release search (`bears.modules.library.release_search`: fielded
      MusicBrainz + Deezer search, ranking, a failing source named in `failed`) moves into
      `bears.core` and both modules use it (module boundary rule). Its existing tests move
      with it and still pass.
- [x] Album Candidates, one per Release: the Releases the members' own Candidates name, ranked
      by how many members they hold, then earliest date; then the search for the members'
      mostly shared album artist + album; then "Into *X* (your Library)" when the files fit
      an Existing album (linked albums by their cached tracklists, as Library Candidates do).
      Each says "N of M files". The top one is chosen; the manual search box searches for
      another Release.
- [x] Choosing one fetches its tracklist (`bears.core.library.releases.fetch_tracklist`) and
      places each member by `bears.core.library.matching.match_tracks` (release track id,
      recording id, ISRC, title + length within 3 s).
- [x] Near-misses in the tests next to the matches: a live version 27 s longer doesn't place;
      "Vol. 1" vs "Vol. 2"; a compilation holding 6 of 14 ranks below the album holding 13 of
      14. Run the ranking on a few real album folders (ask the user for some, as
      `docs/matching.md` asks) and quote each hit and miss in this file when done.
- [x] The tracklist: per Release track its number (disc-number when there are discs), title,
      its artist credit when it isn't the album artist, length, and its file under it; Missing
      for none; a file on no track under **Not on this Release**; two files on one track both
      flagged.
- [x] Artist credits are written once with each artist Navidrome will create highlighted
      inside them (the source's Separate artists, else `BEARS_NAVIDROME_ARTIST_SPLIT`), with
      the tooltip "N artists in Navidrome: …". The credit-splitting is pure logic with a
      Vitest test.
- [x] Album Candidates are recomputed when a member finishes matching or joins; while some
      match, the panel says "Matching 8 of 12 files".
- [x] A Release whose tracklist can't be fetched says so in the Tracks column and leaves the
      others choosable.
- [x] Recorded fixtures in `tests/fixtures/http/` for the moved search and the tracklists,
      faked with `tests/http_wire.py`.
- [x] The full pre-commit hook passes.

## Real-album ranking run (2026-12-25)

Each folder of `test_music/` (the user's real files, not in git) went through Bears' own
matching with the default Candidate sources and real network, then the album panel
(`album_detail`), in a throwaway in-memory DB. Not checked, for lack of material or service:
**AcoustID** (no `BEARS_ACOUSTID_API_KEY` in the main checkout's `.env`, so every member was
matched by its own tags plus the iTunes/Deezer text search, iTunes unreachable from here), and
the **MusicBrainz half of the album search** for 6 of 7 folders (MusicBrainz answered 503 and
the panel said "Couldn't search MusicBrainz."). The MusicBrainz Releases below come from the
files' own `musicbrainz_albumid` tags.

Hits:

- **Imagine Dragons / Smoke + Mirrors** (`Disc 1/` 10 + `Disc 2/` 11): the disc folders made one
  Incoming album of 21 files. Top: Deezer "Smoke + Mirrors (Deluxe)", 21 tracks, "21 of 21
  files", every file on its track (Deezer lists the deluxe as one disc, 1-21). Below it the
  files' MusicBrainz "Smoke + Mirrors" (17 of 21) and Deezer's 13-track standard edition (2 of
  21).
- **Linkin Park / From Zero (deluxe edition)** (14): the deluxe edition (MusicBrainz, 14 tracks,
  "14 of 14") outranks the standard "From Zero" (Deezer, 11 of 14); 14 of 14 placed.
- **Compilations / Agression** (4): the compilation itself ranks first (MusicBrainz "Agression",
  Various Artists, 2000, "4 of 4"), the four files on tracks 3, 4, 7 and 11, the other 9 tracks
  Missing. No original album of the themes was offered at all.
- **Akon / Trouble** (15): MusicBrainz "Trouble" (2006-02-13, 15 tracks) "15 of 15". Both
  "Locked Up (remix)" files are placed apart, as the Release has two: `13 - Locked Up
  (remix).flac` on 13, `Akon feat. Taz & Styles P - Locked Up (remix).flac` on 15 (by their
  release track ids). Below it Deezer "Trouble" (5), "Locked Up" (3), "Trouble Deluxe Edition" (3).
- **Avicii / AVĪCI (01)** (6): MusicBrainz "AVĪCI (01)" "6 of 6", all placed; Deezer's
  "AVĪCI (01)" second (5 of 6).
- **2Pac / Greatest Hits / Disc 2** (2): grouped at `Greatest Hits/`; MusicBrainz "Greatest
  Hits" (2 discs, 25 tracks) "2 of 2", the files on 2-5 "Changes" and 2-6 "California Love
  (original version)", the other 23 Missing.

Misses:

- **Akon / Trouble:** `16 - Easy Road.flac` is placed on 12 "I Won't": MusicBrainz gives "I
  Won't" the ISRC `USUR10301218` the file carries too, and ISRC is the third rule, before title.
  The file's tags say track 16 of that Release, which lists 15. Worth an issue: an ISRC match
  whose titles share nothing.
- **Akon / Konvicted** (13): Deezer "Konvicted" (12 tracks) ranks first, named by 10 members'
  Deezer Candidates, above the files' own 13-track MusicBrainz Release, named by only 9 (four
  files' tags lack the album id). On the Deezer one 10 of 12 tracks get a file;
  `11 - Once in a While.flac` and `12 - Don't Matter.flac` stay under Not on this Release
  (Deezer titles them "Once In A While (Album Version Edited)", and "Don't Matter" is there
  as track 12 with a length over 3 s off the file's), and `13 - I Wanna Love You (remix).flac` has no
  track. Choosing the MusicBrainz one by hand is the fix today; ranking by members named
  counts a source's Candidates, not the Release's fit.
- **Compilations / Agression:** with no MusicBrainz, the album search for "Various Artists" +
  "Agression" filled the list with unrelated Deezer albums ("Various Artists Album, Pt. 4",
  soundtracks). They rank below the right one but are noise.
