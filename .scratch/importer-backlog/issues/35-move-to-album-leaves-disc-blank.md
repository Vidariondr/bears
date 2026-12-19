# 35: Move to album leaves the disc number blank, so Navidrome shows the track as "Disc 0"

**What's wrong:** Move to album (Library track modal, ticket 21) copies the target album's
album-wide tags (album, album artist, year, MusicBrainz Album Id) and takes track and disc numbers
only from a matched Release track. A track whose file has no disc tag, moved into an album whose
tracks are all on disc 1, keeps a blank disc. Navidrome then shows that album with a "Disc 0"
holding the moved track beside disc 1. Expected: when the target album's tracks share one disc
number and no Release track matched, the moved track gets that disc number (or the preview
offers it).

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

## Found by hand

`/manual-test` of the Library, commit `8d6d3ab` (branch `library`), case "Move to album": open
the Low Hum track modal, **Move to album…**, search `slip`, pick The Slip, **Move anyway**, then
the two `scripts/manual-env navidrome --rescan`.

Expected: Low Hum is in The Slip (it was: the case passed), alongside the album's other track.

User's note, verbatim: "it added it as Disc 0. I don't know if that's by design." Asked where:
in Navidrome.

## Evidence

`scripts/manual-env tags` on the files after the run (Low Hum was moved back by Undo):

```
Nine Inch Nails/The Slip/01 - 999,999.mp3   track 1  disc 1
Quiet Room/Hum Sessions/01 - Low Hum.mp3    track 1  disc -
```

The move's tag rules are in `backend/bears/modules/library/track_edits.py` (move-to-album).
