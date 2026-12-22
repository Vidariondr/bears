# 01: In Library misses an owned track when the Library file has another recording of the song

**What's wrong:** a Playlist track the user owns isn't marked In Library when ListenBrainz and the
Library file name different MusicBrainz recordings of the same song. `LibraryIndex.match`
(`backend/bears/modules/discovery/in_library.py`) lets the MBIDs decide whenever both sides have
one (`same_track`, since the code review's P4), so the artist + title match never runs.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

## Found at /manual-test

Commit tested: `24496dd` (Discovery slice 1, `3941b97..24496dd`). Case "In Library":

> The seeded Library has Avicii's *AVĪCI (01)*, which contains **Without You**. Your Weekly
> Jams (Dec 21) lists "Without You" by "Avicii feat. Sandro Cavazza" (row 43). On that Playlist's
> page, find that row.
>
> Expected: the row reads "In Library" and its text is greyed. The header and the Dec 21
> Weekly Jams card both say "50 tracks · 1 in Library". [...]

Result: fail. The user's note:

> it says 0. it should show in my library.

## Evidence

- `GET /api/discovery/rows` after the run: the Weekly Jams Dec 14 card (also lists the song) has
  `"track_count":50,"in_library":0`.
- The Library file `Avicii/AVĪCI (01)/04 - Without You.flac`: `MUSICBRAINZ_TRACKID`
  `5e4fa98a-1303-4ed6-b751-4952ba24f190`, artist "Avicii; Sandro Cavazza".
- ListenBrainz's Playlist track: recording `079ee901-df42-4b44-b32d-7973bad674c3`, creator
  "Avicii feat. Sandro Cavazza".
- MusicBrainz (`/ws/2/recording/{id}?inc=artist-credits+releases+isrcs`):
  - `5e4fa98a…`: "Without You", Avicii feat. Sandro Cavazza, 182000 ms, ISRC `SE5R71700107`,
    on *AVĪCI (01)* 2017-08-11.
  - `079ee901…`: on *AVĪCI (01)* releases `ca30dbd8-617a-44a2-83ba-e90f484c0a76` and
    `6d306f37-46dc-4dca-be1f-986efba3f4e3`, both 2017-08-10 (XW). (Its full summary didn't
    come back: MusicBrainz stopped answering during the check; fetch it again at triage to
    compare length and ISRCs.)

Same song, same album title, two recording ids on different editions. Even with the MBIDs set
aside, the names wouldn't match: the Library's artist is "Avicii; Sandro Cavazza" against
"Avicii feat. Sandro Cavazza" (the preview code already splits credits like this:
`_CREDIT_JOINS` and `_credited` in `preview.py`).

Open questions for triage: should a differing MBID still allow a name match (and how is a live
take or a remix kept out then: length, the title's version)? Or does Bears ask MusicBrainz
whether two recordings share an ISRC or a work? Per `docs/agents/issue-tracker.md`, the rule
gets run against real pairs before it's `ready-for-agent`, with near-misses that must not match
(e.g. "Without You (Avicii remix)" by another artist, a live take).
