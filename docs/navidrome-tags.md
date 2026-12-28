# Navidrome's tag mappings (which file tags it reads, and how)

Navidrome reads tags through a built-in mapping file (`resources/mappings.yaml` in its source,
adapted from Picard's tag map). This is an excerpt for the tags Bears writes or has to reason
about. Read it before changing which tags Bears writes, clears or compares; the PID side is in
`navidrome-pid.md`.

**Version:** Navidrome 0.65.0 (`deluan/navidrome:latest`, image
`sha256:8560a5ef6227…`, extracted 2026-12-17); 0.66.0 (`deluan/navidrome:0.66.0`, image
`sha256:96b8b82db6f1…`, extracted 2026-12-28) differs only by `browsable: true` on some tags
(mood, releasetype, grouping, ...) and a comment: the roles split now applies to all remaining
role tags, not only single-valued ones (Bears models no role tags). Same aliases, same splits. Check the version first
(`docker image inspect deluan/navidrome:0.66.0 --format '{{index .Config.Labels "org.opencontainers.image.version"}}'`);
if it has moved, extract again:

```sh
cid=$(docker create deluan/navidrome:0.66.0); docker cp "$cid":/app/navidrome <scratch>/navidrome; docker rm "$cid"
nix shell nixpkgs#binutils -c strings -n 4 <scratch>/navidrome > <scratch>/strings.txt
grep -n "^# Tag mapping adapted from" <scratch>/strings.txt   # the YAML starts here; read with sed -n, not grep (the binary is 78 MB)
```

Aliases are lower-case; `txxx:<desc>` is an ID3 user text frame, `----:com.apple.itunes:<name>`
an MP4 freeform atom, bare names are Vorbis/APE keys. Some aliases in the binary are split by
non-printable MP4 atom bytes (`©nam` shows as `nam`); they are dropped below, and single-line
entries are condensed to `field: aliases: [...]`.

## Artists: splitting, and the multi-valued tags

```yaml
# Applies to single valued ARTIST and ALBUMARTIST tags. Won't be applied if the tag is multivalued or the multivalued
# versions are available (ARTISTS and ALBUMARTISTS)
artists:
  split: [" / ", " feat. ", " feat ", " ft. ", " ft ", "; "]
# Applies to all remaining single-valued role tags (composer, lyricist, arranger...)
roles:
  split: ["/", ";"]
```

```yaml
  artist:        aliases: [ tpe1, artist, author, iart ]
  artists:       aliases: [ txxx:artists, artists, ----:com.apple.itunes:artists, wm/artists ]
  albumartist:   aliases: [ tpe2, albumartist, album artist, album_artist, aart, wm/albumartist ]
  albumartists:  aliases: [ txxx:album artists, albumartists ]
```

So "K/DA" (no spaces) stays one artist, "A / B" and "A feat. B" split, "A, B" and "A & B" don't;
an `ARTISTS`/`ALBUMARTISTS` tag, when present, wins outright (issue 20). The split matches
ignoring case ("A Feat. B" splits), trims each part and drops empty ones
(`model/tag_mappings.go`, `compileSplitRegex`, Navidrome master, read 2026-12-18).

Bears writes the lists as ID3 `TXXX:ARTISTS` / `TXXX:ALBUMARTISTS`, Vorbis `ARTISTS` /
`ALBUMARTISTS` and MP4 `----:com.apple.iTunes:ARTISTS` / `----:com.apple.iTunes:ALBUMARTISTS`.
Navidrome's tag reader (`adapters/gotaglib/gotaglib.go`) names a TXXX frame by its description
(TagLib's property map) and an MP4 freeform atom by its name after `----:com.apple.iTunes:`,
lowercased, so these become `artists` / `albumartists`. A description with a space,
`ALBUM ARTISTS`, would become `album artists` and match no alias, despite the
`txxx:album artists` entry above.

Checked against Navidrome 0.65 in `scripts/manual-env` (2026-12-18): with these spellings, an MP3
and a FLAC each got their `ARTISTS` and `ALBUMARTISTS` names as separate participants
(`GET /api/song`, `participants.artist` / `participants.albumartist`), also where the list
differed from the `ARTIST`/`ALBUMARTIST` string. MP4 is unchecked (no seeded M4A).

## MusicBrainz ids: "track id" means two different things

```yaml
  musicbrainz_recordingid:
    aliases: [ ufid:http://musicbrainz.org, musicbrainz_trackid, musicbrainz track id, ----:com.apple.itunes:musicbrainz track id, musicbrainz/track id ]
  musicbrainz_trackid:
    aliases: [txxx:musicbrainz release track id, musicbrainz_releasetrackid, ----:com.apple.itunes:musicbrainz release track id, musicbrainz/release track id]
  musicbrainz_albumid:
    aliases: [ txxx:musicbrainz album id, musicbrainz_albumid, musicbrainz album id, ----:com.apple.itunes:musicbrainz album id, musicbrainz/album id ]
```

Navidrome's field `musicbrainz_trackid` (the one in its default track PID expression) is the
**release track** id. The tag Bears writes as "MusicBrainz Track Id" (ID3
`TXXX:MusicBrainz Track Id`, Vorbis `musicbrainz_trackid`) is the **recording** id, which
Navidrome reads as `musicbrainz_recordingid`. So the PID check reads Navidrome's
`musicbrainz_trackid` from the release track id tag (`TrackTags.musicbrainz_releasetrackid`,
issue 22), not from the recording id; `navidrome-pid.md` lists the tag behind each PID field.

## Other fields Bears writes or touches

```yaml
  title:        aliases: [ tit2, title, inam ]
  album:        aliases: [ talb, album, wm/albumtitle, iprd ]
  track:        aliases: [ track, trck, tracknumber, trkn, wm/tracknumber, itrk ]
  disc:         aliases: [ tpos, disc, discnumber, disk, wm/partofset ]
  recordingdate: aliases: [ tdrc, date, recordingdate, icrd, record date ]   # type: date
  releasedate:  aliases: [ tdrl, releasedate, wm/year, year ]                # type: date
  originaldate: aliases: [ tdor, originaldate, tory, originalyear, ... ]     # type: date
  replaygain_track_gain: aliases: [ txxx:replaygain_track_gain, replaygain_track_gain, ----:com.apple.itunes:replaygain_track_gain ]
  replaygain_track_peak: aliases: [ txxx:replaygain_track_peak, replaygain_track_peak, ----:com.apple.itunes:replaygain_track_peak ]
  comment:      aliases: [ comm:description, comment, description, icmt ]   # maxLength: 4096
  lyrics:       aliases: [ uslt:description, lyrics, unsyncedlyrics ]       # type: pair (per language)
  genre:        aliases: [ tcon, genre, wm/genre, ignr ]   # split: [ ";", "/", "," ], album: true
  composer:     aliases: [ tcom, composer, wm/composer, imus, writer, txxx:writer, iwri ]
```

The `additional` section (fields only for smart playlists, not shown as track details) includes
`copyright` (`tcop`), `encodedby` (`tenc`), `encodersettings` (`tsse`), `license` (`wcop`,
`txxx:license`), `key` (`tkey`), `isrc`, `barcode`, `asin`, `grouping`, `language`. A download's
`COMM` URL comment, by contrast, is a main field and shows in Navidrome (issue 19).
