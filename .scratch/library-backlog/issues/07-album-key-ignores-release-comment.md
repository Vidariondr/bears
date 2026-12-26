# 07: Two editions that differ only by release comment are one Bears album

**What's wrong:** Bears groups tracks into albums with `album_key`
(`backend/bears/core/library/grouping.py:56`), which says it groups "like Navidrome's default
album PID (`musicbrainz_albumid|albumartistid,album,albumversion`)" but leaves `albumversion`
out:

```python
    if musicbrainz_albumid and musicbrainz_albumid.strip():
        return f"mbid:{musicbrainz_albumid.strip().lower()}"
    return f"tags:{normalised(album_artist)}\x1f{normalised(album)}"
```

Since library-backlog 04, Bears reads and writes the release comment (`TrackTags.album_comment`,
the MusicBrainz Album Comment tag), and `bears.core.tags` maps Navidrome's `albumversion` to it
(`_PID_FIELDS["albumversion"] = "album_comment"`, `tags.py:562`). So two editions of an album
with the same album artist and name, no MusicBrainz album id, and different comments (say
"Black" and "Black" with `Streaming release`) are two albums in Navidrome and one in Bears' Library:
its album page, Missing tracks, Scattered folders, the importer's Existing album and every other
`album_key` user (`grouping`, `tracklists`, `lookup`, `fit`, `proposals`, `scan`,
`library_edits/engine.py`) treat them as one.

Found while building library-backlog 04 (its notes: "`album_key` (grouping) still ignores
albumversion: two comment-only editions without MB ids group as one Bears album while Navidrome
splits them (not done; possible follow-up)"). No sighting in the user's files yet: the one
comment-tagged track in `test_music/`, `8 Graves/Black (Streaming release)/01 - Bury Me Low.mp3`,
reads `album='Black'`, `album_comment='Streaming release'`,
`musicbrainz_albumid='93b92c1a-4091-473c-bd43-33ae99b0bc1e'` (`read_tags`, 2026-12-26), so it
groups by its release id; the folder beside it, `8 Graves/Black/`, holds only `cover.jpg`.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage
