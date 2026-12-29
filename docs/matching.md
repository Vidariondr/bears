# Matching rules: which tracks Bears counts as the same song

Every rule that decides "the Library has this" by artist + title, with the real pairs it must
match and the near-misses it must not. A spec or brief that defines or reuses one of these rules
names its row here and runs it against the pairs before it is `ready-for-agent`
(`docs/agents/issue-tracker.md`); a new rule gets a row. Real pairs are the tags of a file from the
maintainer's own music against the live service's entry for the same song.

## The rules

| Rule | Where | Compares |
| --- | --- | --- |
| Playlist row In Library (and the preview's Library file) | `discovery/in_library.py` `LibraryIndex.match` (`core/library/same_song.py` `same_song`) the same recording MBID; otherwise `same_song` (a shared credited artist and the same `title_key`), and when both sides have a recording MBID and they differ, also both lengths known and within 3 s (`LENGTH_TOLERANCE`) |
| Search row In Library (results, album page, Top songs) | the same, with no MBID (Deezer has none) | `same_song` |
| Discovery preview (Deezer's clip of a Playlist track) | `discovery/preview.py` `best_preview` | a credited artist (its own `_credited`) against Deezer's one artist, the same `title_key` (Deezer's full title, or its `title_short` for a remaster), and length within 10 s (`DURATION_TOLERANCE_S`) when both have one |
| Search album card | `in_library.LibraryAlbums.has_album` | `match_key(album artist, album title)` |
| Search artist card | `in_library.LibraryAlbums.has_artist` | `normalised(album artist)` |
| Incoming album: file on a Release track | `importer/album_review.py` `place` (`core/library/matching.py` `match_tracks`, `same_track`) | release track id, recording MBID, ISRC, then same disc + track number + `normalised` title + length within 3 s |
| Incoming album: album Candidate ranking | `album_review._named_releases`, then `release_search.rank` | Releases the members' own Candidates name, by members held then earliest year; then the search for the shared album artist + album, by track count against the files |

`match_key` and `normalised` (`core/library/same_track.py`, `core/library/grouping.py`): NFKC,
casefolded, whitespace collapsed; nothing else is stripped.
`match_key` stays the key of Download requests and Verification (it is stored).

`same_song` (`core/library/same_song.py`), In Library's rule:

- **Artists** (`credited_artists`): the whole credit, each artist it joins (` feat. `, ` feat `,
  ` ft. `, ` ft `, ` featuring `, ` vs. `, ` x `, ` & `, ` + `, ` • `, and `,` `;` `/` followed by
  a space, any case), and a Library file's Separate artists. Two tracks match when the sets share
  one. The whole credit keeps band names: "Simon & Garfunkel" matches itself.
- **Titles** (`title_key`): every bracketed group starting with `feat.`, `feat`, `ft.`, `ft`,
  `featuring` or `with` is dropped, and an unbracketed ` feat. …` / ` ft. …` / ` featuring …` up
  to the next bracket or the end. Other groups stay: "(Remix)", "(Live)", "(Radio Edit)".
- **Folding** (`folded`), artists and titles: `’ ‘ ” “` made straight, `‐ ‑ – —` made `-`,
  accents dropped (NFKD, combining marks removed), then `normalised`.
- No length check of its own: a Trimmed file is still the song. `LibraryIndex.match` adds one
  only for two different recording MBIDs (below).

Real pairs it matches (Library file → Deezer), unit-tested in
`backend/bears/tests/core/test_same_song.py`: "Avicii; Rita Ora | Lonely Together" → "Avicii",
"Avicii feat. Joe Janiak | Bad Reputation" → "Avicii", "2Pac, Elton John | Ghetto Gospel" →
"2Pac", "Arcane; Bea Miller | Playground (…)" → "Bea Miller", "Alec Benjamin | Let Me Down
Slowly" → "… (feat. Alessia Cara)", "Alex Warren | Burning Down" → "… (with Joe Jonas)", "2Pac |
Changes feat. Talent" → "Changes", "Aerosmith | Cryin’" → "Cryin'", "a‐ha" (U+2010) → "a-ha",
"André Rieu | España Cañi" → "Espana Cani", "Aronchupa, Little Sis Nora" → "AronChupa". The
prototype run over every file of the maintainer's test music (203, Deezer's top 10 each, 2026-12-25) found 44
files the old whole-tag rule missed; the 14 still missed are other versions, covers or odd tags.

Known limitations (accepted):

- A composer credit matches every performance: "Amy Dorfman; Ludwig van Beethoven | Fur Elise"
  is In Library for any Deezer "Für Elise" credited to Beethoven.
- A featuring version counts as the song: "… | What Have They Done To Us" (119 s) matches Mako's
  "(ft. Sasha Alex Sloan)" version (200 s).
- The preview's Deezer lookup (`discovery/preview.py` `best_preview`) still splits credits with
  its own `_CREDIT_JOINS` (no `/`, no folding of artist names); its titles use `title_key`.

## The Discovery preview's rule

`best_preview` (discovery-backlog 02): titles on both sides go
through `title_key`, so a bracketed `(feat. …)` / `(with …)` credit is set aside and every other
group stays. Real pairs (ListenBrainz artist / title → Deezer `search/track` result, 2026-12-25),
unit-tested in `backend/bears/tests/modules/discovery/test_preview_title.py`, "Usher / Yeah!"
also live in `test_live_matching.py`:

- Matches: "Usher / Yeah!" → "Yeah! (feat. Lil Jon & Ludacris)" (USHER, 250 s); "Mark Ronson
  feat. Bruno Mars / Uptown Funk" → "Uptown Funk (feat. Bruno Mars)"; "Ed Sheeran & Justin
  Bieber / I Don't Care" → "I Don't Care (with Justin Bieber)"; a wanted "Uptown Funk (feat.
  Bruno Mars)" → the same.
- Near-misses: "Uptown Funk" → "Uptown Funk (feat. Bruno Mars) (Trinidad James Remix)"; "Old
  Town Road" → "Old Town Road (feat. Billy Ray Cyrus) (Remix)"; "I Don't Care" → "I Don't Care
  (Acoustic)"; "Lonely Together" → "Lonely Together (Alan Walker Remix)"; Drake's "One Dance" →
  Michael Williams' "One Dance (Reprise Drake Feat. Kyla & Wizkid)" (the group starts with
  "Reprise"); "Piercing Light (Mako remix)" → "Piercing Light".

## Pitfalls seen in real data

- **Credits with several artists.** Library files credit every artist ("Avicii; Rita Ora",
  "Avicii feat. Joe Janiak"); Deezer credits the main one ("Avicii"); ListenBrainz writes "Avicii
  feat. Sandro Cavazza". Comparing the whole artist tag missed all three; `same_song` compares
  credited artists (discovery-backlog 06). Pinned by
  `backend/bears/tests/modules/discovery/test_live_matching.py` (`-m live`).
- **Credits and typography in titles.** Deezer writes "Let Me Down Slowly (feat. Alessia Cara)",
  files "Changes feat. Talent"; files have curly apostrophes ("Cryin’"), U+2010 hyphens ("a‐ha")
  and accents Deezer drops ("España Cañi" / "Espana Cani"). `title_key` and `folded` set them
  aside.
- **Two recording MBIDs for one song** on different editions of an album: "Without You",
  `5e4fa98a…` (clean, 182.0 s) in the file, `079ee901…` (explicit, 181.673 s) at ListenBrainz:
  same work, a shared ISRC. Differing MBIDs no longer rule a file out: `same_song` decides, with
  both lengths known and within 3 s, which keeps out a live take or an edit under the same title
  (discovery-backlog 01). A missing length on either side keeps it out. No MusicBrainz lookups.
  Unit-tested in `backend/bears/tests/modules/discovery/test_in_library.py`: the pair matches;
  186 s, no Playlist length, "Without You (Otto Knows Remix)" (213 s) and another artist's
  "Without You" at 182 s don't.
- **Editions with another title** ("Doolittle" against "Doolittle (Remastered)"): cards don't
  match them. Accepted in `docs/specs/discovery-search.md`.

## Near-misses that must stay apart

"Song" against "Song (Live)", "Song (Remix)", "Song (Acoustic)"; the same title by another
artist ("Lonely Together" by Rita Ora alone against Avicii's); "Vol. 1" against "Vol. 2".
For `same_song`, from the real run: "Alan Walker | Faded (Shuffle Remix)" against "Faded";
"Mr. Saxobeat" against "Mr. Saxobeat (Radio Edit)"; "Być kobietą" against "Być Kobietą (Live)";
"2WEI | Kickstart my Heart" against Mötley Crüe's (a cover); "Uptown Funk" against "Uptown Funk
(feat. Bruno Mars) (Trinidad James Remix)" (the remix group stays); "Joe Janiak | Bad
Reputation" against Avicii's (no shared artist).
