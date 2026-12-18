# 29: Accepting into an Existing album makes a second album in Navidrome

**What's wrong:** Bears says Incoming track **B** (Nine Inch Nails – Lights in the Sky) joins the
Existing album *The Slip*, where library track **A** (999,999) is. But after Accept it doesn't end
up in the same album.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Found by hand at `76bccac` (issue 15's manual test), regression case "Existing album".

Steps: *(online)* open **B** (Nine Inch Nails – Lights in the Sky) and Accept.

Expected: Bears says it joins the Existing album *The Slip* (where A is). Accept puts it in the
same folder as A, and Navidrome shows one album with two tracks, not two albums.

User's note:

> it didn't put it in the same album

Likely cause (checked after the round, not confirmed in Navidrome because the environment had
been reset): B's only Candidate is the AcoustID one (`acoustid+musicbrainz`, 0.98,
`fits_existing_album: true`), and it carries `musicbrainz_albumid` `12b57d46-a192-499e-a91f-7da66790a1c1`.
A's library file has no MusicBrainz Album Id tag at all (ffprobe: title, artist, track, album,
disc, date, genre, copyright, comment, album_artist). Navidrome's default album PID is
`musicbrainz_albumid|albumartistid,album,albumversion` (`docs/navidrome-pid.md`), so B gets an
album PID from its release id and A from album artist + album: two albums, even in one folder.
Bears' Existing album check only compares the folder the layout template renders.

Open questions for triage: should joining an Existing album keep the album's own MusicBrainz
Album Id (or its absence) instead of the Candidate's? Should the Existing album check compare
the album PID (as `core.pid` computes it) rather than the folder? Does this overlap issue 01
(fuzzy Existing album names)?

- [ ] Accepting a track into an Existing album gives it the same Navidrome album PID as the
      album's tracks
