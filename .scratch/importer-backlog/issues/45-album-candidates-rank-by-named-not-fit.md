# 45: Album Candidates rank by how many members' Candidates name a Release, not how well it fits

**What's wrong:** for `Akon/Konvicted` (13 files) Deezer's 12-track "Konvicted" ranks first,
above the files' own 13-track MusicBrainz Release. From the album-review 02 real-album run
(`.scratch/album-review/issues/02-album-candidates.md`, "Misses"): "named by 10 members' Deezer
Candidates, above the files' own 13-track MusicBrainz Release, named by only 9 (four files'
tags lack the album id). On the Deezer one 10 of 12 tracks get a file [...] ranking by members
named counts a source's Candidates, not the Release's fit." The spec's "ranked by how many
members they hold" (`.scratch/album-review/spec.md`, Matching) may mean placed files.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

## Comments

### /manual-test, 2026-12-26 (commit `6927003`, branch `backlog-run`)

Case "Incoming album: Edit tags" (Akon/Konvicted (more)/, three files): Result: fail. The
user's note:

> Akon & Snoop Dogg aren't split. Also, I don't think it showed "joining Kovnicted in library"

The split half was the case's mistake: Navidrome's split rules (`GET /api/importer/status`:
`"artist_split":[" / "," feat. "," feat "," ft. "," ft ","; "]`) don't cut " & ", and Navidrome
lists one artist "Akon & Snoop Dogg" (`/api/song` participants). The case now uses
`Akon feat. Snoop Dogg`.

The "joining" half is this issue, with a consequence beyond the wrong default:

- Neither Konvicted album had a Release picked by hand (no `PUT /api/importer/albums/{id}/release`
  in the log before either `accept`), and every track went in as `"chosen_candidate_id":
  "deezer:108938"`. On a fresh reset, `GET /api/importer/albums/{Akon/Konvicted}`:
  `"chosen_id":"deezer:108938"`, held 3, above `musicbrainz:7d5476fe-…` held 2, though all
  three files are tagged `musicbrainz_albumid 7d5476fe-7ce6-4f18-85e6-d23fa1a8cb4c`
  (`scripts/manual-env tags`): *Shake Down*'s Candidates are acoustid+musicbrainz
  (`8401afe6-…`), deezer and itunes, with no tags-only one naming its own Release.
- Accepting with the Deezer Release drops what the files carried: *I Wanna Love You*'s source
  file has `musicbrainz_albumid 7d5476fe-…`, `musicbrainz_releasetrackid c2048d7c-…` and
  `artists Akon; Snoop Dogg`; its `final_tags` have none of them.
- With no `musicbrainz_albumid`, the new Library album gets no release link
  (`library_release_links` after accepting `Akon/Konvicted`: 14 rows, all `musicbrainz|tags`,
  none for `7d5476fe-…` or `108938`), so `fits` (`bears/core/library/fit.py:132`: "Only albums
  with a cached tracklist are considered") can't offer `Akon/Konvicted (more)` "Into
  *Konvicted* (your Library)": its Releases after that Accept are `deezer:108938` (3),
  `musicbrainz:7d5476fe-…` (2) and two compilations, none from the Library.
- Two more Konvicted files on their own folder do the same: `Akon/Konvicted (again)/`
  (09 - Gangsta Bop, 10 - Tired of Runnin') chooses `deezer:108938` (held 2) over
  `musicbrainz:7d5476fe-…` (held 1). Seeded now, look-only, for the new regression case
  "Incoming album: the files' own Release comes first".
