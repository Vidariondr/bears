# Navidrome Persistent IDs (PIDs) and Bears

Navidrome assigns every track and album a Persistent ID (PID), which it uses to recognise a
track across rescans and moves, so its favorites, playlists, ratings and play counts stay with
it. (They point at the track's id, which isn't the PID: see "What Navidrome stores".) Any Bears
code that edits tags or moves
library files must go through `bears.core.pid.check_pid_impact` first — this file is the
research behind why, verified against Navidrome's own docs (not assumed from general
Subsonic-server knowledge).

## How it actually works (corrected from an earlier wrong assumption)

The PID is **tag-based by default since Navidrome v0.55, not path-based**. Moving a file to a
different folder does **not** change its PID by default.

- **Track PID** default: `musicbrainz_trackid|albumid,discnumber,tracknumber,title`
- **Album PID** default: `musicbrainz_albumid|albumartistid,album,albumversion`

Field names here are Navidrome's, not the file's tag names. The PID check
(`bears.core.tags.pid_impact`, and `replacement_pid_impact` for a re-import that replaces a
library file) reads each field Bears models from these file tags (Picard's
names; the evidence is Navidrome's own tag mappings in `navidrome-tags.md`):

| Navidrome PID field | File tag (ID3 / Vorbis / MP4) | `TrackTags` field |
|---|---|---|
| `musicbrainz_trackid` | the MusicBrainz **release track** id: `TXXX:MusicBrainz Release Track Id` / `musicbrainz_releasetrackid` / `----:com.apple.iTunes:MusicBrainz Release Track Id` | `musicbrainz_releasetrackid` |
| `musicbrainz_albumid` | the MusicBrainz release id: `TXXX:MusicBrainz Album Id` / `musicbrainz_albumid` / `----:com.apple.iTunes:MusicBrainz Album Id` | `musicbrainz_albumid` |
| `title`, `tracknumber`, `discnumber` | the standard title, track and disc tags | `title`, `track`, `disc` |
| `albumartistid`, `album` | the album artist (from the album artist, Separate album artists or artist tags: "Album artist" below) and the album tag | `album_artist`, `album_artists`, `artist`, `artists`, `album` |
| `albumversion` | the Release's disambiguation comment: `TXXX:MusicBrainz Album Comment` / `musicbrainz_albumcomment` / `----:com.apple.iTunes:MusicBrainz Album Comment` (library-backlog 04) | `album_comment` |

The tag Picard calls "MusicBrainz Track Id" (`TXXX:MusicBrainz Track Id` / `musicbrainz_trackid`)
is the **recording** id, Bears' `TrackTags.musicbrainz_trackid`. Navidrome reads it as
`musicbrainz_recordingid`, which no default PID expression uses, so changing it changes no PID.
Fields Bears doesn't model (`musicbrainz_recordingid`) never count as present or edited. So
writing, changing or clearing the album comment on an album without a `musicbrainz_albumid`
changes its album PID, like an album rename.

Bears groups its own Library albums the same way (`bears.core.library.album_key`, #24): the
`musicbrainz_albumid` when present, else album artist + album + release comment
(`albumversion`), each normalised for case and spacing. A track without a comment keeps the key
it had before the comment counted, so two editions that differ only by comment are two albums in
Bears as in Navidrome, and writing or clearing a comment moves tracks to another album key as a
rename does. A Library from before that was regrouped once at start, from the stored tags
(`bears.core.library.regroup`).

Expression syntax: `priority_field|fallback_field1,fallback_field2,...`. The priority field
wins when present; otherwise the PID is derived from concatenating the fallback fields.

A PID changes only when a tag referenced in its expression changes:

- Editing `musicbrainz_trackid`/`musicbrainz_albumid` directly always changes the PID.
- If the priority field is **absent**, editing any fallback field (e.g. `title`,
  `tracknumber`, `album`) changes the PID.
- If the priority field is **present** and untouched, editing fallback fields (even `title`)
  does **not** change the PID.

### Album artist

`albumartistid` is a hash of the album artist Navidrome **displays** (`mf.AlbumArtist`,
lowercased), not of an artist id. Navidrome picks that string in this order:

1. the album artist tag (`ALBUMARTIST`, its values joined), when the file has one;
2. else the Separate album artists (`ALBUMARTISTS`), joined by the artist joiner (`" • "` by
   default);
3. else the first album-artist participant, which with no album artist tag at all is the
   **first track artist**: the first Separate artist (`ARTISTS`), else the artist tag cut by
   Navidrome's split rules (Bears' copy: `settings.navidrome_artist_split`);
4. a file flagged as a compilation with no album artist tag gets "Various Artists" in step 3
   instead. Bears doesn't read the compilation flag, so it keys such a file by its first track
   artist.

So Separate album artists count only on a file without an album artist tag, and on a file with
neither, an artist edit can re-key the album. Bears follows the same order everywhere it names
an album artist: `bears.core.library.album_artist_name`, used by the album grouping
(`album_key_of`), the folder layout (`layout_tags`) and the PID check (`_album_artist_view` in
`core/tags.py`, which uses the whole artist tag in step 3 when it has to be split, since the split
rules may differ from Navidrome's). `tests/core/test_album_artist_rule.py` fails if they drift
apart.

Source: Navidrome `model/metadata/map_participants.go` (`mapParticipants`, `getArtistValues`,
`mapDisplayAlbumArtist`), `map_mediafile.go` (`ToMediaFile`, which sets `mf.AlbumArtist` before
computing the PIDs) and `persistent_ids.go` (`getPIDAttr`, case `"albumartistid"`), master branch,
read 2026-12-20.

### What a PID change costs

A PID change on its own loses nothing for a track: a file that changes at the same path keeps
its id, and its favorites, ratings and playlist entries point at the id (next section). The track
PID matters when the path changes, where it is how Navidrome matches the moved file to its old
entry: the retag + move landmine below. An album PID change at the same path gives the album a
new id; what that does to the album's star and rating is in the next section too.

## What Navidrome stores (observed in 0.65.0, re-checked in 0.66.0)

Observed by the maintainer, by hand (Navidrome 0.65.0, `deluan/navidrome:latest`), with
before/after values in importer backlog issue 27's Comments, and re-checked on 0.66.0 (below):

- The track PID is its own column, `media_file.pid`, next to the track's id, `media_file.id`.
  No API returns the PID: Subsonic songs and the native `/api/song` only have `id`.
- Favorites (`annotation.item_id`) and playlist entries (`playlist_tracks.media_file_id`) point
  at the id.
- A retag in place that changed the PID (a release track id added) kept the id, so the favorite
  and the playlist entry stayed.
- A move with the PID unchanged (a rename in the same folder) kept the id and the PID and
  updated the path.
- Albums have no PID column: `album.id` is what changes when the album PID does. Album stars and
  ratings are `annotation` rows with `item_type` `album`, pointing at `album.id`.
- An album PID change in place (a release id, `musicbrainz_albumid`, added or changed) gave the
  album a new id, and its star and rating moved to the new id. Every track kept its id, star,
  rating and playlist entry, though the track PID changed too (through `albumid`). When the
  album had a second track that kept the old album PID, the album **split in two**: the
  retagged track's new album took the star and rating, and the old album, still holding the
  other track, was left without them. Before/after in importer backlog issue 25's Comments:

  ```
  one-track album (Waveforms), release id added by a Bears Replace:
    album id   3mGsDh6sMG88hd21qasIei -> 07B6ddFKJjPs6bLkvyaZT7   starred before and after
    Pure Tone  id 1VygbVq3KpORgFAknrByfp, pid 5G88dWWtFD6jGAzex5q3fq -> 56upaB6AhUgGKvDwYcVll4,
               still starred and in the playlist
  two-track album (The Slip, starred, rated 5), release id added to 999,999 only:
    02ITk4VSP2UwFcyUQqthb1  The Slip  (Lights in the Sky)  no star, no rating
    0QUiJcA0MWHMdEyr3JiN6U  The Slip  (999,999)            starred, rated 5
  ```

Re-checked on Navidrome 0.66.0 (`deluan/navidrome:0.66.0`, 2026-12-28) with three changes in
one scan, each on its own file of AVĪCI (01), then a Navidrome rescan:

```
Friend of Mine   release track id changed   id 301eBh22b9RbSgGBNU38Tj kept,
                                            pid 7KeqbZzF5mzaeEFgvvmbss -> 7DMGkMBBSAsrjntVBdRTGD,
                                            still a favorite and in the playlist
Lonely Together  file renamed, same folder  id 4ofH6sASICbIC0EYrMKY57, pid 2iAOcn1T3IQycb7nUczFMI
                                            kept, path updated
You Be Love      release id changed         track id, pid, favorite, playlist entry kept; the album split:
                                            2LSzpWfm5EBs5RqtttoVaX (new release id, You Be Love) starred,
                                            5B03my0OggNNHNyC4nDWPi (the other four tracks) lost its star
```

So a Bears Replace, which writes to the library file's own path, keeps every track's favorites,
ratings and playlist entries whatever the tags do; only an album PID change shows, as above
(`LibraryCollision` in the importer turns that into the Replace warning).

Navidrome's file watcher (on by default) scans a changed library file within about a minute,
without `--rescan`. A library file left broken or half-changed for a while is therefore
something Navidrome sees: a file overwritten with junk kept its id and favorite but showed as
"01 - Pure Tone" under [Unknown Album] until a Replace restored it (issue 25's manual test).

That's retags and one move, not the retag + move case below. Check a new claim before
relying on it: note each track's id and PID (`media_file.pid` in Navidrome's database), each
album's id, the starred albums, the favorites and the playlist; make the change, rescan, and
compare. Check
both a retag and a move: a retag alone suggested "the id follows the path", which the move
disproved.

## The actual landmine: retag + move in the same scan

Navidrome's own docs warn that **retagging and moving a file in the same scan cycle** can
break this reconciliation — it can't distinguish "same track, moved and retagged" from "old
track deleted, new track added," and treats it as delete+create, orphaning that track's
favorite/playlist link.

**Rule for `importer` and `library`**: when an operation needs both a tag edit and a file
move/album change, sequence them — apply the tag edit, let a Navidrome scan settle, then do
the move (or the reverse) — rather than doing both before Navidrome ever rescans.

Library edits get this from `bears.core.library_edits`: every edit goes through its `apply`,
which retags at once and leaves the move pending until Navidrome's `getScanStatus` says a scan
started after the retag has finished (`library_edits/moves.py`).

## Cover art is exempt

Embedded pictures (front cover, back cover, booklet scans) aren't tags any PID expression can
name, and a Folder cover (`cover.jpg` beside the tracks) isn't a track at all. So writing,
replacing or clearing cover art can't change a PID, and code that only does that
(`bears.core.covers`, the importer's cover step on Accept) doesn't call `check_pid_impact`.
A cover change that comes with a tag edit or a move still goes through the check for that
edit or move.

## ReplayGain is exempt

ReplayGain tags (`REPLAYGAIN_TRACK_GAIN`/`_PEAK`, `REPLAYGAIN_ALBUM_*`, and Opus'
`R128_TRACK_GAIN`/`R128_ALBUM_GAIN`) are loudness measurements, not identity: Navidrome's
default PID expressions don't use them, and no realistic custom expression would (a track's
identity can't hinge on a value that changes whenever it's re-measured or re-encoded). So
writing or removing them (`bears.core.replaygain`, the importer's ReplayGain step on Accept)
doesn't call `check_pid_impact`. Accept's PID check on the normal tags it writes is unchanged.

## A Trim is exempt

The audio editor's Trim (`bears/modules/audio_editor/`, its README's "Editing a Library track")
replaces a track's audio and nothing a PID can see: the original's whole tag block is copied
onto the trimmed file unchanged, the file keeps its path (no move), and the only tag it writes
is its track gain, which is ReplayGain (exempt, above). The length changes, but that's the
audio, not a tag. So `trim.save` doesn't call `check_pid_impact`. A Trim that ever changed a
tag beyond ReplayGain, or moved the file, would have to run the check for that change.

## Deleting a Leftover folder is exempt

A Leftover folder (`bears.core.library.leftovers`) holds no file Navidrome counts as audio
(every `audio/*` extension in its `mime_types.yaml`, and more), so it has no track and no PID
to lose: the Library's Leftover delete (`modules/library/leftovers.py`) doesn't call
`check_pid_impact`, and refuses a folder that has gained audio since it was listed.

## Navidrome's PID settings per library (0.65+)

Since 0.65 the expressions can also be set per library (Settings → Libraries → Persistent IDs),
overriding the global `PID.Track`/`PID.Album`. Navidrome's `library` table holds the override
(`pid_album`, `pid_track`; empty means "Use global setting") and what the last scan used
(`scanned_pid_album`, `scanned_pid_track`); the native `GET /api/library` (admin) shows only
the override, as `pidAlbum`/`pidTrack`. When 0.65 dropped `releasedate`, a migration pinned the
old album expression (`musicbrainz_albumid|albumartistid,album,albumversion,releasedate`) as a
per-library override on libraries already scanned, so their album ids didn't change. A library
scanned since 0.64 or earlier therefore still uses it; Bears doesn't read it yet (importer
backlog 52). Special values: `folder`, `album_legacy`, `track_legacy`. Checked on 0.66.0 in the
manual env (a fresh library: `pid_album` empty, `scanned_pid_album` the 0.65 default) and in
the docs page (last modified 2026-11-30).

## Why PID expressions are configurable in Bears, not hardcoded

Rather than hardcode Navidrome's current default (which has already changed once, in v0.65,
when `releasedate` was dropped from the album expression to stop mixed-format albums
splitting), Bears stores the user's actual `PID.Track`/`PID.Album` expression strings as
settings (`pid_track_expr`, `pid_album_expr` in `bears/config.py`), defaulting to Navidrome's
current default if the user hasn't customized theirs. `bears.core.pid.parse_pid_expression`
parses whatever expression is configured — Navidrome default, legacy path-based, or a fully
custom one (e.g. Discogs-ID-based) — so the impact check stays correct regardless of version
or customization, with no version-specific logic to maintain.

## What changed in 0.66 (read 2026-12-28)

Nothing in the PID system: `consts/consts.go` (the defaults), `model/metadata/persistent_ids.go`
and `map_participants.go` are the same at v0.65.0 and v0.66.0, and the 0.66.0 binary embeds the
same default expressions, `mime_types.yaml` and tag aliases as 0.65.0's (its `mappings.yaml`
only gains `browsable` flags: `navidrome-tags.md`). What touches a library Bears edits:

- #6701: non-UTF-8 tags are now read as Windows-1252, so after a full scan artists and albums
  without MusicBrainz ids whose names showed `�` get new ids and lose their stars and ratings,
  with no migration. That is Navidrome's own upgrade, not a Bears edit.
- #6706: every database timestamp becomes INTEGER Unix milliseconds on first start; older
  versions can't read the converted database. Bears reads no Navidrome timestamps.
- #6712: `getScanStatus` hides `error` from non-admins; Bears reads only `scanning`.

## One unrelated historical event, for context

Navidrome v0.64 did a one-time internal ID-format rewrite (different from the PID tag
formula above) that caused real data loss for some third-party tools that didn't adapt to it.
That was a one-off migration event tied to that specific version, not an ongoing per-edit risk
from the PID system itself.

## Sources

- [Customizing Persistent IDs in Navidrome](https://www.navidrome.org/docs/usage/configuration/persistent-ids/)
- [Navidrome 0.65.0 release notes](https://freedom.tech/posts/2026-11-29-navidrome-0-65-0/)
- [Navidrome v0.66.0 release](https://github.com/navidrome/navidrome/releases/tag/v0.66.0) (published 2026-12-22)
- [Keep your library data through Navidrome 0.64 — SUB/WAVE](https://www.getsubwave.com/news/surviving-the-navidrome-id-change)
