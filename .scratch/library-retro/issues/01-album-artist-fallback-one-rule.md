# 01: One album-artist fallback rule for grouping, layout and the PID check

**Status:** resolved (2026-12-20)

**Blocked by:** None

From the Library build's retro (2026-12-19). Grouping (`core/library/grouping.py`), the folder
layout (`core/library_layout.py`) and the PID check (`_PID_FIELDS` in `core/tags.py`) each
handled a file with no album-artist tag their own way. The review fixes P1/P5 (commits on
`library`, `git log --grep "review P1"`) aligned them, but nothing keeps them aligned, and
`docs/navidrome-pid.md` doesn't mention the fallback.

1. **Check it first.** Confirm against Navidrome's source or a real instance
   (`scripts/manual-env`, a file with no album-artist tag) that Navidrome's album artist falls
   back Separate album artists → album artist → track artist, and that the three places above
   now follow the same order. Quote the evidence here under `## Comments`. If Navidrome does
   something else, that's the bug to fix instead.
2. Write the rule in `docs/navidrome-pid.md`, with its source.
3. Add one test that feeds the same tag sets (album artist set, only Separate album artists,
   only track artist, none) to the album key, the layout path and the PID check, and fails when
   they disagree.

## Comments

**2026-12-20, checked against Navidrome's source (master, `model/metadata/`).** The order the
ticket assumed was wrong: the album artist **tag** comes first, Separate album artists second.

`map_mediafile.go`, `ToMediaFile`, sets the display album artist before the PIDs:

```go
mf.Participants = md.mapParticipants()
mf.Artist = md.mapDisplayArtist()
mf.AlbumArtist = md.mapDisplayAlbumArtist(mf)

// Persistent IDs
pid := lib.EffectivePID()
mf.PID = md.trackPID(mf, pid)
mf.AlbumID = md.albumID(mf, pid.Album)
```

`persistent_ids.go`, `getPIDAttr`: `case "albumartistid": return hash(str.Clear(strings.ToLower(mf.AlbumArtist)))`

`map_participants.go`:

```go
func (md Metadata) mapDisplayAlbumArtist(mf model.MediaFile) string {
	fallbackName := consts.UnknownArtist
	if md.Bool(model.TagCompilation) {
		fallbackName = consts.VariousArtists
	}
	return cmp.Or(
		md.mapDisplayName(model.TagAlbumArtist, model.TagAlbumArtists),
		mf.Participants.First(model.RoleAlbumArtist).Name,
		fallbackName,
	)
}
```

`mapDisplayName` is `cmp.Or(strings.Join(tags[ALBUMARTIST], joiner), strings.Join(tags[ALBUMARTISTS], joiner))`.
With neither tag, the album-artist participants fall back to the track artists (`albumArtists =
artists`, or "Various Artists" when the compilation flag is set), and `getArtistValues` takes
`ARTISTS` when present, else splits `ARTIST`, so `.First(...)` is the first track artist.

What Bears did before: grouping and layout used `album_artist or artist` (the whole artist tag,
never the Separate album artists); the PID check put Separate album artists first and counted
any change to either. Fixed: one `album_artist_name` (`core/library/grouping.py`) in Navidrome's
order for the grouping (also the album table's album artist), the layout and the PID check; a
migration resets `mtime_ns` so the next scan re-keys stored albums. Rule and source in
`docs/navidrome-pid.md` "Album artist"; `tests/core/test_album_artist_rule.py` checks the three
agree. Not covered: the compilation flag (Bears doesn't read it), noted in the doc.
