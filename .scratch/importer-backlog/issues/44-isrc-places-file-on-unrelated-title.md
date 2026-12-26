# 44: An ISRC match places a file on a track whose title shares nothing with it

**What's wrong:** an Incoming album's placement (`bears.core.library.matching.match_tracks`)
puts a file on a Release track by ISRC even when the titles have nothing in common. Seen in the
album-review 02 real-album run (`.scratch/album-review/issues/02-album-candidates.md`, "Misses"):
`Akon/Trouble/16 - Easy Road.flac` is placed on 12 "I Won't": "MusicBrainz gives "I Won't" the
ISRC `USUR10301218` the file carries too, and ISRC is the third rule, before title. The file's
tags say track 16 of that Release, which lists 15."

**Blocked by:** None

**Category:** bug

**Status:** needs-triage
