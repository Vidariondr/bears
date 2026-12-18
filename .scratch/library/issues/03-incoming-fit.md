Type: grilling
Blocked by: 02
Status: resolved
# When an Incoming track fits an album

## Question

When does an Incoming track fit a Library album (recording on the album's Release, matched by MusicBrainz recording id, ISRC, or title)? On Accept into that album, are the album's Release tags written or the Candidate's? Scenario: 'One More Time' arrives as the 2000 single; Discovery is in the Library.

Constraint from **Where an album's Release link is stored**: most albums may have no Release
link (linking is manual), so fit must also work without one: Release id from the tags, else
album artist + album name.

## Answer

Resolved 2026-12-18 (grilling with the user).

1. **Existing album, redefined**: a Candidate's own album already is a Library album, grouped
   like the album PID (Release id, else album artist + album). Replaces today's folder-based
   check; the album's track list and the "track number already taken" warning stay, read from
   the Library.
2. **Fits** (new): the Candidate is on a different Release, but its recording is on a *linked*
   Library album's Release (the 2000 "One More Time" single vs Discovery). Needs the cached
   tracklist, so an unlinked album never fits. Recording matching: MusicBrainz recording id,
   then ISRC, then normalized title + length within ±3 s, shown weaker ("probably fits").
3. **Two cases of a fit**: it **fills a Missing track** ("fills track 1 of *Discovery*"), or
   it's a **duplicate** ("already in your Library as *Discovery* track 1"), pointing at
   Reject or Replace (with its PID warning). A duplicate never blocks Accept.
4. **Library Candidate**: each fitting album adds a Candidate "Into *Discovery* (your
   Library)", no cap, sorted to the top: Missing-track fills first, then plain Album before
   compilation, then earliest date. Accepting it is an ordinary Accept. The Library becomes a
   Candidate source.
5. **Tags it writes**, so the track lands in the same album PID: album-level fields (album,
   album artist + Separate artists, year, release id, release type…) copied from the album's
   existing files; position (disc, track number, release track id) from the cached tracklist;
   recording-level fields (title, artist + Separate artists, recording id, ISRC) from the
   matched Candidate. Answers the open point in **Where an album's Release link is stored**:
   **Write Release to files** writes ids only (`musicbrainz_albumid` + each matched track's
   release track id), never album name or year.
6. **No match found** tracks still get fit: the same check runs on the file's own tags, which
   then supply the recording-level fields.
7. **Candidate ids first**: Candidates get stable ids, replacing `candidate_index` /
   `chosen_index` (Accept, pre-Accept check, cover URLs; an unknown id is refused with "reload").
   Its own importer build issue, landing before fit. Then Library Candidates are recomputed
   each time a track is served and always sorted to the top; manual search results keep their
   append order.
8. **Library module disabled**: the scan and fit still run (the data lives in `bears.core`);
   only by-hand linking is gone, so fit then works only for albums with a Release id in tags.
