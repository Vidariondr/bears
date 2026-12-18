Type: grilling
Blocked by: 01
Status: resolved
# Where an album's Release link is stored

## Question

Is an album's Release link written into the files as MusicBrainz Album Id (Navidrome sees it; album PID changes, star moves, partial writes split the album) or kept only in Bears' database (no PID effect, can hold a Deezer/iTunes id, lost with the DB)? How does an album with no Release get linked by hand?

## Answer

Resolved 2026-12-18 (grilling with the user).

1. **Both places, the files win.** Bears' database holds every album's Release link. When an
   album's files carry `musicbrainz_albumid`, the scan takes the link from the tags and it can't
   be overridden in the database: one truth. An album with no id in its tags can get a
   database-only link. If the database is lost, links from tags come back on the next scan and
   database-only links are gone (accepted).
2. **Linking never writes files.** Linking by hand only stores the link (no PID change, no
   warning). Writing the MusicBrainz id into the files is a separate album action, "Write
   Release to files": an ordinary album-wide edit under **Edit safety in the Library** (PID
   warning "the album's star moves to the new album", all-or-nothing, Undo). Which tags it
   writes besides `musicbrainz_albumid` follows the Accept-into-album answer in **When an
   Incoming track fits an album**.
3. **Sources: MusicBrainz and Deezer only.** No iTunes links (no ISRCs, so Missing tracks
   could only match by title; ~20 calls/min).
4. **Linking by hand**: "Link Release" on the album view searches MusicBrainz and Deezer with
   fielded album artist + album queries, ranks results by fit of track count, date and status,
   and previews each result's tracklist next to the album's tracks. A MusicBrainz or Deezer
   release URL/id can be pasted instead.
5. **On demand only.** Bears never links albums in the background. An unlinked album shows "No
   Release linked" with a "Find Release" button; nothing is linked without the user's pick.
   Consequence for **When an Incoming track fits an album**: fit must work without a link, by
   Release id from the tags, else by album artist + album name (each Candidate already carries
   its own Release). The link adds Missing tracks and catches name mismatches
   ("Discovery (Remastered)"). A user-started "Link all albums" job is left as fog.
6. **Tracklist cached.** A linked Release's tracklist is stored in the database so Missing
   tracks show offline; it refreshes on "Refresh Release" or when the link changes.
