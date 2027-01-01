# Bears

Self-hosted music discovery, download, and library management that sits alongside a Navidrome
server. Files arrive in an import folder, get matched to metadata, reviewed, and moved into the
library.

A capitalised term is an internal name: it stays out of what the user reads
(CODING_STANDARDS.md "User-facing copy"), unless its entry ends with `_UI label_: yes`, which
means the app shows it as a control, heading or field label. `scripts/check-glossary-copy`
reads these lines.

## Language

### Library

**Library**:
The artists, albums and tracks in the user's music folder, as Bears knows them, and the screen
for browsing and editing them: hand-editing tags, Separate artists, cover art, moving a track to
another album. It can play a track to preview it, but it is not a music player; listening is
Navidrome's job.
_Avoid_: tag editor, collection, catalogue
_UI label_: yes

**Missing track**:
A track on an album's Release that isn't in the Library.
_Avoid_: gap, absent track, hole
_UI label_: yes

**Release link**:
Which Release a Library album is, as Bears knows it: read from the album's tags when they name
one, otherwise picked by hand. Linking alone never changes the files.
_Avoid_: match, release match, album id

**Proposed Release**:
A Release that Link all albums suggests for an album with no Release link. It becomes the
album's Release link only when the user confirms it.
_Avoid_: suggested match, auto-link

**Library scan**:
Bears reading the music folder to notice files added, removed, retagged or moved by something
other than Bears. It runs on its own now and then, or when the user asks for a rescan.
_Avoid_: sync, index, refresh

**Leftover folder**:
A folder in the music folder with no audio in it, only files left behind, such as a cover from
an album whose tracks have since moved elsewhere.
_Avoid_: orphan folder, empty folder, stale folder

**Dismissed folder**:
A Leftover folder the user took off the Library's list, with everything under it, so it's never
offered for Delete. It can be brought back, and it's forgotten once the folder is gone.
_Avoid_: kept folder, ignored folder, excluded folder
_UI label_: yes

**Pending move**:
A Library track that has been retagged and is waiting for Navidrome to rescan before Bears moves
its file to the path the new tags call for. Retagging and moving before a rescan would lose the
track's favorites and playlist entries.
_Avoid_: queued move, deferred move
_UI label_: yes

**Scattered album**:
A Library album whose tracks don't share one album folder. Disc subfolders under one parent,
each holding a single disc, count as one album folder. Judged from the files, never from the
layout template.
_Avoid_: split album, spread album

**Gather**:
Moving every track of a Scattered album to the path the layout template gives it, so the album
ends up in one album folder. A move only: no tags change.
_Avoid_: consolidate, merge folders, tidy
_UI label_: yes

**Rename artist**:
Changing an artist's name everywhere the Library credits it: as album artist, as artist (also
inside "X feat. Y"), and in Separate artists. Renaming onto a name that already exists merges
the two spellings into one artist. Navidrome sees the new name as a new artist.
_Avoid_: merge artists, find and replace, artist edit
_UI label_: yes

**Spelled two ways**:
One artist the Library credits under names that differ only in case, accents, hyphen or dash
variants, or punctuation ("All-4-One" and "All‐4‐One"), so Navidrome shows two artists. The
Library flags them and offers Rename artist to keep one spelling. Names that differ by a word
("The Chromatics", "Alter Bridge") are other artists.
_Avoid_: duplicate artist, artist variant, near-duplicate
_UI label_: yes

**Undo**:
Putting back the tags, path and (after a trim or Redownload) audio a Library track had before an
edit. An undo is itself an edit and gets the same warnings, but it can't be undone in turn
(there is no Redo).
_Avoid_: revert, rollback
_UI label_: yes

**Redownload**:
Asking for a new copy of a Library track's audio, to replace a bad rip. The new file is reviewed
like any Incoming track; the Library track keeps its tags and its place.
_Avoid_: re-fetch, replace download, upgrade
_UI label_: yes

**Audio editor**:
The screen for making a Trim of one Library track, showing its waveform and playing the result
before it is saved. It only opens Library tracks; on its own it points the user to the Library.
_Avoid_: trimmer, waveform editor
_UI label_: yes

**Trim**:
A saved change to a Library track's audio made in the Audio editor: cutting from the start
and/or the end, fading in from the new start and/or out to the new end. The format and quality
stay the same, and so do the tags, apart from track gain, which is measured again. It can be
undone like any edit.
_Avoid_: cut, audio edit, crop
_UI label_: yes

**Download request**:
Asking for one track to be downloaded: from the Library, a Redownload of a Library track or a
Missing track; from Discovery, a track the user picked that isn't in the Library; from the
Downloader, a YouTube link the user pasted. What arrives is reviewed in the importer like any
Incoming track.
_Avoid_: download job, fetch request, wishlist

### Downloading

**Download source**:
Where the downloader looks for a track: Soulseek (through slskd) or YouTube. The user puts them
in order, and each Download request tries the next source only when the current one runs out.
_Avoid_: downloader, provider, backend

**Soulseek try**:
Asking a Soulseek peer for a file that reached the peer and went wrong slowly (stuck or queued
too long) or brought a file Verification didn't confirm. Soulseek runs out for a Download
request after 5; asks that never reached the peer, or that it refused at once, aren't tries.
_Avoid_: attempt (for the ones that count), retry

**slskd trouble**:
slskd can't be reached, or isn't logged in to Soulseek. It says nothing about any peer or file,
so it's never counted against one; Bears waits briefly for slskd before giving up on Soulseek.
_Avoid_: peer offline, Soulseek down

**Verification**:
Checking, by its audio (AcoustID), that a downloaded file is the track that was asked for,
before it goes to the importer. A file the user picked by hand isn't checked.
_Avoid_: validation, fingerprint check, match

**Unverified download**:
A downloaded file that Verification didn't confirm: AcoustID says it's another song, or doesn't
know it. It waits for the user to Let it through or Discard it.
_Avoid_: rejected download, failed download, mismatch

**Let through**:
Sending an Unverified download to the importer anyway, where it is reviewed like any Incoming
track.
_Avoid_: approve, accept, override
_UI label_: yes

**YouTube option**:
A YouTube video offered as the source for a Download request, with a link to watch it there.
_Avoid_: search result, candidate, suggestion

**Waiting for a pick**:
A Download request that has reached YouTube and waits for the user to Pick a YouTube option,
paste a link of their own, or Let through one of its Unverified downloads.
_Avoid_: needs approval, pending, awaiting choice
_UI label_: yes

**Pick**:
Choosing the YouTube option (or pasted link) to download for a Download request.
_Avoid_: approve, select, accept
_UI label_: yes

**Discard**:
Throwing away an Unverified download.
_Avoid_: reject, delete
_UI label_: yes

### Importing

**Incoming track**:
A file that arrived in the import folder, from the moment it is noticed until it is accepted or
rejected. Short form "incoming" where space is tight.
_Avoid_: import, pending import, file, row

**Incoming album**:
Several Incoming tracks reviewed and accepted together as one album: one Release (or one set of
album-wide tags) for all of them, each file matched to one of its tracks. Files that arrive in
the same folder become one on their own; the user can also put Incoming tracks together by hand,
take one out, or break it up.
_Avoid_: batch, group, album mode, album review
_UI label_: yes

**Accept**:
Tagging an Incoming track with a chosen Candidate (or hand-entered tags) and moving it into the
library.
_Avoid_: import, approve
_UI label_: yes

**Reject**:
Declaring an Incoming track the wrong file (not the right song, or a bad rip) and setting it
aside; it can be brought back within 7 days.
_Avoid_: discard, delete, skip
_UI label_: yes

**Candidate**:
A complete proposed set of tags for one file, from one source, with a confidence.
_Avoid_: match, suggestion, proposal

**Candidate source**:
Something that proposes Candidates: an outside service, from a text search ("artist title") or
by identifying the audio of a file, or the Library itself. iTunes, Deezer, MusicBrainz, AcoustID
and the Library are Candidate sources.
_Avoid_: provider, metadata API, matcher

**Separate artists**:
The individual artists a track (or album) is credited to, each its own artist in Navidrome with
its own page: "Calvin Harris" and "Rihanna" for a track whose Artist reads "Calvin Harris feat.
Rihanna". Without them, Navidrome splits the Artist string by its own rules.
_Avoid_: artists list, multi-artist, ARTISTS tag
_UI label_: yes

**Leftover tag**:
A tag an Incoming track arrived with that Bears neither writes nor keeps (a download site's
comment or URL, an encoder name, another tagger's ids). Accept removes leftover tags; it keeps
genre, lyrics, composer, ReplayGain and embedded pictures (the Embedded cover among them). The
Release's comment (Picard's MusicBrainz Album Comment) and the disc total are Bears' own tags,
never leftover.
_Avoid_: junk tags, extra tags, stale tags

**Release**:
One published edition of an album: the original, a remaster, a regional edition, a single, a
compilation. The same recording is usually on several. An identified track gets one Candidate
per Release, and everything a Candidate proposes about the album comes from its Release.
_Avoid_: edition, version, pressing
_UI label_: yes

**Existing album**:
An album already in the Library that a Candidate's own album is: accepting the Candidate adds
the track to it as is.
_Avoid_: album fit, matching album

**Library Candidate**:
A Candidate for putting an Incoming track into a Library album whose Release has the same
recording, though the track arrived from another Release (a single, a compilation). It takes
the album's own album tags, so the track joins that album rather than starting a new one. It
either fills a Missing track or duplicates a track the album already has. It is also offered,
never as the first pick, for a Library album by the same album artist whose name is the
track's album without an edition suffix ("Doolittle" for "Doolittle (Remastered)").
_Avoid_: library match, fit candidate, album suggestion

**Album Candidate**:
One Release an Incoming album could be, offered with how many of its files it holds ("11 of 12
files"): a Release its members' own Candidates name, one a search for their album finds, or a
Library album they fit ("Into *Doolittle* (your Library)"). Choosing one places each file on
one of its tracks.
_Avoid_: album match, release candidate

**Replacement Candidate**:
The Candidate a Redownload gives the file it brings in: accepting it replaces that Library
track's audio and keeps the track's tags. Sorted above every other Candidate.
_Avoid_: redownload candidate, swap

### Discovery

**Discovery**:
The screen for finding music the user doesn't have yet: playlists made by outside services,
each track playable as a preview and marked when it's already in the Library, with tracks
picked there becoming Download requests.
_Avoid_: recommendations page, explore, candidate queue
_UI label_: yes

**Playlist series**:
A recurring kind of playlist an outside service makes for the user, such as ListenBrainz's
Weekly Exploration or Daily Jams. Each new edition adds a Playlist to it; the older ones stay.
_Avoid_: playlist type, feed, source

**Playlist**:
One dated edition of a Playlist series: a fixed list of tracks. Bears keeps it after the
service drops it, until the user deletes it.
_Avoid_: edition, issue, snapshot
_UI label_: yes

**Search**:
Looking up artists, albums and tracks in an outside catalogue from Discovery, and browsing an
artist's top songs and discography or an album's tracks, to preview them and pick tracks to
download. Nothing found is kept. Not the same as filtering the Library.
_Avoid_: lookup, browse, find
_UI label_: yes

**In Library**:
What a Discovery track or album is when the Library already has that song: by one of the same
artists and with the same title, whatever edition, take or format the file is. A live take, a
remix or another artist's version is a different song.
_Avoid_: owned, already have, matched
_UI label_: yes

### Loudness

**ReplayGain**:
Loudness tags (a gain and a peak) that players use to level volume. **Track gain** levels each
track on its own; **album gain** levels an album as a whole, keeping the loudness differences
between its tracks. On Accept, Bears measures and writes track gain only.
_Avoid_: normalization, volume tags, loudness
_UI label_: yes

### Cover art

**Embedded cover**:
The cover image stored inside an audio file's tags.
_Avoid_: embedded art, APIC, picture

**Folder cover**:
The cover image stored as its own file (`cover.*`, `folder.*` or `front.*`) in an album's
folder, shared by every track in that album.
_Avoid_: cover.jpg, folder art, album art file

**Cover art mode**:
The library-wide choice of where Bears keeps cover art: as an Embedded cover in each file, or as
a Folder cover with the Embedded cover cleared.
_Avoid_: cover setting, art mode

**Chosen cover**:
A cover the user explicitly picked for an Incoming track. On Accept it replaces the Embedded
cover (embedded mode) or the album's Folder cover (file mode). Without one, Accept keeps whatever
cover already exists and only fills in a missing one.
_Avoid_: swap, override, custom cover
