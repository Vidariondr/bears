# Matching rules: which tracks Bears counts as the same song

Every rule that decides "the Library has this" by artist + title, with the real pairs it must
match and the near-misses it must not. A spec or brief that defines or reuses one of these rules
names its row here and runs it against the pairs before it is `ready-for-agent`
(`docs/agents/issue-tracker.md`); a new rule gets a row. Real pairs are a `test_music/` file's tags
(`scripts/manual-env tags FILE`) against the live service's entry for the same song.

## The rules

| Rule | Where | Compares |
| --- | --- | --- |
| Playlist row In Library | `discovery/in_library.py` `LibraryIndex.match` | recording MBID when both sides have one, otherwise `match_key(artist, title)` |
| Search row In Library | the same, with no MBID (Deezer has none) | `match_key(artist, title)` |
| Search album card | `in_library.LibraryAlbums.has_album` | `match_key(album artist, album title)` |
| Search artist card | `in_library.LibraryAlbums.has_artist` | `normalised(album artist)` |
| Incoming album: file on a Release track | `importer/album_review.py` `place` (`core/library/matching.py` `match_tracks`, `same_track`) | release track id, recording MBID, ISRC, then same disc + track number + `normalised` title + length within 3 s |
| Incoming album: album Candidate ranking | `album_review._named_releases`, then `release_search.rank` | Releases the members' own Candidates name, by members held then earliest year; then the search for the shared album artist + album, by track count against the files |

`match_key` and `normalised` (`core/library/same_track.py`, `core/library/grouping.py`): NFKC,
casefolded, whitespace collapsed; nothing else is stripped.

## Pitfalls seen in real data

- **Credits with several artists.** Library files credit every artist ("Avicii; Rita Ora",
  "Avicii feat. Joe Janiak"); Deezer credits the main one ("Avicii"); ListenBrainz writes "Avicii
  feat. Sandro Cavazza". Comparing the whole artist tag misses all three (issues discovery-backlog
  01 and 06). Pinned by `backend/bears/tests/modules/discovery/test_live_matching.py`
  (`-m live`).
- **Two recording MBIDs for one song** on different editions of an album: "Without You",
  `5e4fa98a…` in the file, `079ee901…` at ListenBrainz (issue discovery-backlog 01).
- **Editions with another title** ("Doolittle" against "Doolittle (Remastered)"): cards don't
  match them. Accepted in `.scratch/discovery-search/spec.md`.

## Near-misses that must stay apart

"Song" against "Song (Live)", "Song (Remix)", "Song (Acoustic)"; the same title by another
artist ("Lonely Together" by Rita Ora alone against Avicii's); "Vol. 1" against "Vol. 2".
