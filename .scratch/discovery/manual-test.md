# Manual test: Discovery slice 1, ListenBrainz Playlists (discovery 01–06)

Commits tested: `3941b97..f9ab5dd` (branch `discovery-slice-1`, loaded commit `f9ab5dd`).

The Discovery cases use your real ListenBrainz account, **LB_USER**. ListenBrainz currently
lists 4 Playlists for it: Weekly Exploration and Weekly Jams, each for the weeks of Dec 14 and
Dec 21. It has no Daily Jams. Go through the Discovery cases **top to bottom**: they build on
each other (the username, which Playlists are opened, deleted). The importer/Library cases
further down can be done in any order, before or after.

Not testable by hand here: picking tracks to download, because the manual env has no
downloader. Playing an In Library track's own file needs a track marked In Library; see
"In Library" below.

# Do this first, right after the reset/up

## AcoustID Candidate keeps its release when MusicBrainz is busy

*(first)* *(AcoustID)* Do this first, right after `scripts/manual-env up`, while Bears is still
matching every Incoming track: Accept **audio 0002.mp3** (no tags) from its first AcoustID
Candidate (Complicated, Avril Lavigne, *Let Go*, track 2). After Navidrome's rescan, open the
track's info in Navidrome.

Expected: it shows a MusicBrainz Album Id (`d33a004b-184b-334d-967e-db190cce1caf`) (issue 16: a
MusicBrainz 503 on the follow-up lookup silently left it out, so a later Replace changed the
album PID).

Result: (pass / fail / feels wrong)
Notes:

---

# Discovery

## Empty state with no username

Open **Discovery** in the side menu.

Expected: the page title "Discovery". A box with the bear mark reads "Add your ListenBrainz
username to see your playlists". Below it is a hint to turn on ListenBrainz scrobbling in
Navidrome. "Open Settings" takes you to Settings.

Result: (pass / fail / feels wrong)
Notes:

## A new username starts a check

In **Settings**, under "Discovery", type `LB_USER` in **ListenBrainz username** and press
**Save**. Open **Discovery**.

Expected: "Checking ListenBrainz…" shows for a few seconds, then three rows in this order:
- **Weekly Exploration**: two cards, "Dec 21" first, then "Dec 14".
- **Weekly Jams**: two cards, "Dec 21" first, then "Dec 14".
- **Daily Jams**: "No playlists yet."

Each row has its name and a one-line blurb. Each card shows a 2×2 grid of album covers, its
date, a yellow "New" mark, and "50 tracks · N in Library". No notice line appears.

Result: (pass / fail / feels wrong)
Notes:

## Refresh stores nothing twice

Press **Refresh**.

Expected: "Checking ListenBrainz…" briefly. Then the same four cards, with no duplicates, all
still "New".

Result: (pass / fail / feels wrong)
Notes:

## Phone width

Make the browser window narrow (phone width) on the Discovery home.

Expected: each row's cards scroll sideways inside the row. The page itself never scrolls
sideways.

Result: (pass / fail / feels wrong)
Notes:

## Open a Playlist

Click the **Weekly Jams** card dated **Dec 21**.

Expected:
- The address ends in `/discovery/playlists/<number>`.
- The header has "← Discovery", the cover grid, "WEEKLY JAMS", the title "Weekly Jams, week
  of Dec 21", the counts line, and a "Delete playlist" button.
- A table of 50 tracks, starting with "Yeah!" by Usher. Each row has a play button, a small
  cover, title, artist, album (hidden at phone width) and length.
- Reloading keeps you on this page. "← Discovery" goes back to the home.

Back on the home, that card has lost its "New" mark. The other three still have it.

Result: (pass / fail / feels wrong)
Notes:

## In Library

The seeded Library has Avicii's *AVĪCI (01)*, which contains **Without You**. Your Weekly
Jams (Dec 21) lists "Without You" by "Avicii feat. Sandro Cavazza" (row 43). On that Playlist's
page, find that row.

Expected: the row reads "In Library" and its text is greyed. The header and the Dec 21
Weekly Jams card both say "50 tracks · 1 in Library". The Dec 14 Weekly Jams card also says
"1 in Library", because the track is on that list too. Every other track has no mark.

(Agent's check before the run: the API currently says 0 in Library. The Library file's recording
MBID is `5e4fa98a…` and ListenBrainz's is `079ee901…`, and the MBIDs decide. Tell what the page
shows, and whether you'd count this track as "in my Library".)

Result: (pass / fail / feels wrong)
Notes:

## Preview from Deezer

On the same Playlist, press ▶ on **Without You**, then, while it plays, ▶ on **The Monster**
(Eminem feat. Rihanna).

Expected: the floating player appears and plays a 30-second clip. Its artist line reads
"Avicii feat. Sandro Cavazza · 30-second preview". The second ▶ switches the same player to
The Monster: there is only ever one player. Closing it stops the sound.

Result: (pass / fail / feels wrong)
Notes:

## No preview found

On the same Playlist, press ▶ on **Piercing Light (Mako remix)** (League of Legends feat. Mako,
row 12), then on **Yeah!** (Usher, row 1).

Expected:
- **Piercing Light**: after a moment, the button becomes a "–" whose tooltip says "No preview
  found". Deezer only has the original, not the Mako remix, so this is right. It stays a "–"
  until you leave the page.
- **Yeah!**: it plays a clip. Deezer has it as "Yeah! (feat. Lil Jon & Ludacris)".

(Agent's check before the run: the API says "No preview found" for Yeah!.)

Result: (pass / fail / feels wrong)
Notes:

## No download picking without a downloader

On the same Playlist page.

Expected: no checkboxes, no "Tick all not in Library", and no "Download N tracks" bar. The
manual env has no downloader.

Result: (pass / fail / feels wrong)
Notes:

## Edit rows

On the Discovery home, press **Edit rows**. Move **Weekly Jams** to the top with its up button,
press **Hide** on **Weekly Exploration**, then **Done**. Reload the page. Open
`http://localhost:8100/discovery` in a private window too.

Expected: in both windows, Weekly Jams is the first row and Weekly Exploration is gone. Daily
Jams is still there. The Edit rows panel shows Weekly Exploration struck through, with "Show".

Then press **Edit rows**, then **Show** on Weekly Exploration, and move it back to the top.

Expected: "Checking ListenBrainz…" briefly. Weekly Exploration comes back with both of its
cards, still "New" (hiding deleted nothing). The order is back to Weekly Exploration, Weekly
Jams, Daily Jams.

Result: (pass / fail / feels wrong)
Notes:

## Delete one card

Hover the **Weekly Exploration** card dated **Dec 14** and press its ✕.

Expected: a dialog asks "Delete Weekly Exploration, week of Dec 14? This can't be undone."
**Cancel** keeps the card. Press ✕ again, then **Delete**: the card goes. Press **Refresh** and
reload: it doesn't come back, even though ListenBrainz still lists it.

Result: (pass / fail / feels wrong)
Notes:

## Delete from the Playlist page

Open the **Weekly Exploration** card dated **Dec 21** and press **Delete playlist**, then
**Delete** in the dialog.

Expected: the dialog names "Weekly Exploration, week of Dec 21". After Delete you're back on
the home, and Weekly Exploration reads "No playlists yet." After Refresh and a reload, it's
still empty.

Result: (pass / fail / feels wrong)
Notes:

## Delete a row's opened Playlists

On the **Weekly Jams** row, press **Delete opened (1)**: the Dec 21 one was opened in "Open a
Playlist". Then **Delete**.

Expected:
- The dialog asks "Delete 1 opened Weekly Jams playlist? This can't be undone."
- Afterwards, only the Dec 14 card (never opened, still "New") is left, and the "Delete opened"
  button is gone from that row.
- After Refresh and a reload, Dec 21 stays gone.
- The Daily Jams row never shows "Delete opened".

Result: (pass / fail / feels wrong)
Notes:

## A different username drops the old Playlists

In **Settings**, change **ListenBrainz username** to `rob` (another real ListenBrainz user) and
press **Save**. Open **Discovery**. Then set it back to `LB_USER`, **Save**, and open
**Discovery** again.

Expected:
- Right after saving `rob`, none of LB_USER's cards show, not even for a moment; once
  "Checking ListenBrainz…" ends, rob's Playlists show (all "New").
- Back on `LB_USER`, its Playlists come back as fresh copies of what ListenBrainz still
  lists: all "New" again, and the Playlists deleted in the cases above are back too.

Result: (pass / fail / feels wrong)
Notes:

## Clearing the username (set back)

In **Settings**, empty **ListenBrainz username** and press **Save**. Open **Discovery**.

Expected: the empty state from the first case again.

Result: (pass / fail / feels wrong)
Notes:

---

# Found by the agent before the run (not yet filed)

Checked 2026-12-22 against the running env (`f9ab5dd`) and the live APIs, user LB_USER.

- **In Library misses an owned track.** The seeded Library's "Without You" (Avicii, *AVĪCI (01)*)
  has `MUSICBRAINZ_TRACKID` `5e4fa98a-1303-4ed6-b751-4952ba24f190` and artist "Avicii; Sandro
  Cavazza". ListenBrainz lists it as "Avicii feat. Sandro Cavazza", recording `079ee901-df42-4b44-b32d-7973bad674c3`.
  `GET /api/discovery/rows` gave `in_library: 0` for both Weekly Jams. Since the code review's
  P4, when both sides have an MBID the MBIDs decide, so the name never gets compared (and
  "; " vs " feat. " wouldn't match anyway).
- **Preview misses a "(feat. …)" title.** `GET /api/discovery/tracks/{id}/preview` for "Yeah!" by
  Usher gave 404 "No preview found". Deezer's search returns "Yeah! (feat. Lil Jon & Ludacris)"
  (title_short the same, title_version empty, 250 s), so the title match fails.
- **ListenBrainz bot check.** `GET https://api.listenbrainz.org/1/playlist/{mbid}` sometimes returns
  `200 text/html` "Verifying your browser". It always did with curl's default User-Agent, and
  2 of 4 times with `python-httpx/0.28.1` (Bears' client), while `/createdfor` returned JSON.
  Bears then shows "Couldn't reach ListenBrainz, so these playlists may be out of date." and
  keeps what it already stored. `core/http.py` sends the `listenbrainz` service no
  descriptive User-Agent (`bears_user_agent` is False; MusicBrainz and Discogs have it).

When testing later: run `scripts/manual-env up` on the branch, do the Discovery cases top to
bottom, and add `scripts/manual-env cases` output for the regression list.
