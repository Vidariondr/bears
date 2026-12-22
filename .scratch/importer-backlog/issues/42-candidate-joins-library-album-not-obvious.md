# 42: It isn't obvious which Candidate adds to a Library album and which makes another release

**What's wanted:** in the Candidate list, tell at a glance a Candidate that joins an album
already in the Library ("Into *AVĪCI (01)* (your Library)", or a badged one) from one that would
make a separate album (another release of the same title). The user suggests a colour.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

## Found at /manual-test

Commit tested: `24496dd`. Case "Existing album":

> Open **06 - So Much Better (Avicii remix).flac** (its file names the album *AVĪCI (01)* but not
> its MusicBrainz release; the Library's *AVĪCI (01)* has tracks 01–05).
>
> Expected: the AcoustID Candidate (another release of *AVĪCI (01)*, the EP) isn't badged as
> joining *AVĪCI (01)*: it carries a MusicBrainz Album Id the Library album doesn't have, so it
> would make a second album. Second in the list, Bears offers "Into *AVĪCI (01)* (your Library)".
> [...]

Result: pass. The user's note:

> it should be more obvious which candidate adds to the library or a different release. Maybe a color?

Open questions for triage: colour must not carry the meaning alone (issue 20's rule: "nothing
relies on color alone"). Which colour token, and does a "new album" Candidate get its own mark
too?
