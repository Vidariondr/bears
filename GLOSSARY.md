# Bears

Self-hosted music discovery, download, and library management that sits alongside a Navidrome
server. Files arrive in an import folder, get matched to metadata, reviewed, and moved into the
library.

## Language

### Importing

**Incoming track**:
A file that arrived in the import folder, from the moment it is noticed until it is accepted or
rejected. Short form "incoming" where space is tight.
_Avoid_: import, pending import, file, row

**Accept**:
Tagging an Incoming track with a chosen Candidate (or hand-entered tags) and moving it into the
library.
_Avoid_: import, approve

**Reject**:
Declaring an Incoming track the wrong file (not the right song, or a bad rip) and setting it
aside; it can be brought back within 7 days.
_Avoid_: discard, delete, skip

**Candidate**:
A complete proposed set of tags for one file, from one source, with a confidence.
_Avoid_: match, suggestion, proposal

**Candidate source**:
An outside service that proposes Candidates, either from a text search ("artist title") or by
identifying the audio of a file. iTunes, Deezer, MusicBrainz and AcoustID are Candidate sources.
_Avoid_: provider, metadata API, matcher

**Existing album**:
An album already in the library that a Candidate would add a track to.
_Avoid_: album fit, matching album
