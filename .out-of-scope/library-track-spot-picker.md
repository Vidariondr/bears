# Picking a track's spot on an album by hand

The Library doesn't let the user say which spot on an album's Release a track takes: there is no
picker of the Release's tracks ("1. Rolling in the Deep", "Not on this Release") in the track
modal or inside **Move to album**. Bears places a track itself, from the album's Release
tracklist, and the track modal's Track and Disc fields stay the way to change the numbers by hand.
The Importer's **Track** picker for an Incoming album is a different thing and stays.

## Why this is out of scope

The maintainer asked for it after Move to album "doesn't always match the right track", but
couldn't recall which track that was, and dropped it at triage (2027-01-01) once it was clear
what a picker would need. Writing the numbers isn't enough to make a pick stick:

- **The album page pairs tracks with its Release by rule, not by what the user chose.**
  `match_tracks` tries release track id, recording id, ISRC, and only then position, and the
  position rule needs the same disc and track number **and** the same title **and** a length
  within tolerance. A track whose numbers were set by hand but whose title differs from the
  Release's is still paired wherever the rules put it, or nowhere.
- **Only a MusicBrainz Release has an id to write.** On one, writing the release track id makes
  the pick win (it's the strongest rule). On a Deezer-linked album there's no such tag, so a
  pick would have to be stored in Bears' own database and put ahead of every rule in the
  pairing, then dropped when the album is linked to another Release or the track leaves it.
- **The pairing is one-to-one.** A spot another track holds can't be shared, so a pick would
  push that track off the Release, which needs its own rules and display.

That's a second placement mechanism beside the matching, for a miss nobody can point to.

What triage had settled before it was dropped, in case it comes back: one picker ("Spot on
album") in the track modal and in Move to album, Bears' match preselected; only the linked
Release's tracks, for an album with a cached tracklist; it writes disc, track and (on MusicBrainz)
the release track id as one Library edit behind the PID check; a stored pick for every Release
source; a pick on a taken spot wins it, the other track leaves the Release untouched, and the
picker says "(taken by X)" first.

**Revisit when** a real track is placed wrong by Move to album or by the album's view against its
Release, with its tags in hand: that case shows whether the fix is a picker or a better matching
rule.

## Prior requests

- #47: "Library: choose which spot on an album a track takes (Move to album doesn't always pick
  the right track)" (dropped 2027-01-01)
