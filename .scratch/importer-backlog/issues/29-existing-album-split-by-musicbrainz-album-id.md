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

## Comments

> *From manual testing (issue 18, commit `52d727b`),
> regression case "Mis-tagged title is corrected on Accept" (open C;
> expected: a Candidate titles it "Un désert"; note which release is offered) and "Existing album"
> (open B; expected: it joins the Existing album The Slip and Navidrome shows one album). Still
> seen, and issue 18 makes it more visible: every Release of the same album title is flagged as
> joining the Existing album, each with its own MusicBrainz Album Id. User's notes:*
> "MB provides both, but shows that both add to the existing album, which isn't true since they have different year"
> "MB provides both, but shows that both add to the existing album, which isn't true since they have different year. This creates two albums"
>
> Evidence (2026-12-18), `GET /api/importer/pending`, AcoustID Candidates:
> ```
> Un_dsert.mp3    It's time for adventure 2016 albumid 145108bc fits_existing_album True
> Un_dsert.mp3    It's time for adventure 2021 albumid 1fd06405 fits_existing_album True
> Lights_in_the_Sky.mp3  The Slip 2008 albumid 12b57d46 fits_existing_album True
> Lights_in_the_Sky.mp3  The Slip 2025 albumid d3252f73 fits_existing_album True
> ```
> The library copies they'd join: `Komiku/It's time for adventure/02 - Le Grand Village.mp3` has
> album id `145108bc` (D, accepted from its 2016 Release), and `Nine Inch Nails/The Slip/01 -
> 999,999.mp3` (A) has none. So any Candidate but C's 2016 one gives a second Navidrome album in
> the same folder. The default layout template has no year in the album folder, so the folder
> check calls them all the same album.
