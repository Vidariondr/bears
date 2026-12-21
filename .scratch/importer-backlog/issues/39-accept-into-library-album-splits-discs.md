# 39: Accepting into a Library album keeps the track's own disc, so Navidrome splits the album

**What's wrong:** a track accepted into an album already in the Library (a Library Candidate
"Into *Waveforms* (your Library)", issue 01, or a Candidate joining an Existing album) keeps its
own disc number. When the album's tracks have no disc and the new one has disc 1 (or the other
way round), Navidrome shows the album as "Disc 0" + "Disc 1". Issue 35 fixed the same split for
Move to album (a single-disc target's disc is taken over) and left the importer out of scope.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Found in `/manual-test` of the backlog run (commits `4d0c75e..ada752f`, loaded `ada752f`,
2026-12-21), case "An edition of a Library album is offered "Into" it (issue 01)".

The user's note, verbatim:

> Result: pass
> Notes: was it supposed to move to disc 1?

Asked what they meant, they confirmed it's the Disc 0 / Disc 1 split, and to file it.

**Steps:** an Incoming copy of the seeded Square Deal tone, tagged title "Square Wave", album
"Waveforms (Remastered)", album artist The Oscillators, track 3, **disc 1** (added by a scratch
script for that run). Open it, pick the second Candidate "Into Waveforms (your Library)",
Accept. Look at *Waveforms* in Navidrome.

**Expected:** one *Waveforms* with Pure Tone and Square Wave on the same disc, as Move to album
now gives (issue 35).

**Evidence** (reproduced through the API after a reset, same commit):

```
$ scripts/manual-env pending "Square Wave"
  #  source     title        artist           album                   album artist     track
  0  tags-only  Square Wave  The Oscillators  Waveforms (Remastered)  The Oscillators  3
  1  library    Square Wave  The Oscillators  Waveforms               The Oscillators  3
# POST /api/importer/pending/{id}/accept with Candidate 1's id -> 200

$ scripts/manual-env tags ".../Waveforms/01 - Pure Tone.mp3"     -> track 1, disc -
$ scripts/manual-env tags ".../Waveforms/03 - Square Wave.flac"  -> track 3, disc 1

$ scripts/manual-env navidrome --rescan
  7DwBYud2U8R8nEBQRH6rNV  5G88dWWtFD6jGAzex5q3fq  Pure Tone    The Oscillators/Waveforms/01 - Pure Tone.mp3
  08Wecy2CIDVuXUNMw4Iyk2  7BBHTZ4jNBinyfufrYzZpR  Square Wave  The Oscillators/Waveforms/03 - Square Wave.flac
  3mGsDh6sMG88hd21qasIei  Waveforms  The Oscillators  -
```

One album id (so issue 01 itself works), with one track on no disc and one on disc 1: the split
issue 35's evidence shows Navidrome drawing as "Disc 0" + "Disc 1".

Issue 01's brief says a name-near Library Candidate takes "track and disc number from that
Candidate" (`library_candidates.py`), so this is as built; the gap is that the importer has no
counterpart to issue 35's rule.

Questions for triage:
- Should Accept into a Library album (name-near Library Candidate, Existing album) apply issue
  35's rule: a single-disc album's disc (blank included) is taken over, a multi-disc album keeps
  the track's own disc with a warning when it's blank? Can it share `move_to_album`'s rule, given
  the module boundary (importer and library only share `bears.core`)?
- Should the tag comparison and the library-path preview show the disc Accept will write?
- Recording-based Library Candidates take disc from the Release tracklist; do they stay as is?
