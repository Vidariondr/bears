# 06: Search rows miss an owned track whose Library artist tag credits several artists

**What's wrong:** a Search track row (results, album page, Top songs) isn't marked In Library when
the Library file's artist tag names more than one artist ("Avicii; Rita Ora", "Avicii feat. Joe
Janiak") and Deezer credits the track to the main artist only ("Avicii"). Search matches by
`match_key(artist, title)` alone (no MBID from Deezer), and `LibraryIndex`
(`backend/bears/modules/discovery/in_library.py`) keys each Library track by its whole `artist`
tag, so `"avicii; rita ora\nlonely together"` never meets Deezer's `"avicii\nlonely together"`.
Album cards and the artist card are marked (they compare the *album* artist, "Avicii"), so the
album page contradicts its own card: the card says "In Library", the page "0 of 6 in Library".

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

## Found at /manual-test

Commit tested: `5f510cf` (branch `discovery-search`, `f9a0ba9..5f510cf`). Case "Search: album
page counts tracks tagged with several artists":

> Search `avicii`, open the album card *AVĪCI (01)*, then go back and open *TIM*.
>
> Expected: *AVĪCI (01)*: "2017 · 5 of 6 in Library", with *Friend Of Mine*, *Lonely Together*,
> *You Be Love*, *Without You* and *What Would I Change It To* "In Library" [...], only *So Much
> Better (Avicii Remix)* tickable. *TIM*: *Bad Reputation* "In Library" [...], "1 of 12 in
> Library".

Result: fail. The user's note:

> 0 of 6, and 0 of 12

## Evidence

- `GET /api/discovery/albums/46092912` (*AVĪCI (01)*): 0 of 6 rows with `library_track_id`;
  *Lonely Together* has `match_key` `'avicii\nlonely together'`, `library_track_id` null.
  `GET /api/discovery/albums/95920312` (*TIM*): 0 of 12; *Bad Reputation* `'avicii\nbad
  reputation'`, null.
- The Library files (`scripts/manual-env tags`):
  - `Avicii/AVĪCI (01)/02 - Lonely Together.flac`: artist `Avicii; Rita Ora`, artists `Avicii;
    Rita Ora`, album_artist `Avicii` (likewise Friend of Mine "Avicii; Vargas; Lagola", You Be
    Love "Avicii; Billy Raffoul", Without You "Avicii; Sandro Cavazza", What Would I Change It To
    "Avicii; AlunaGeorge").
  - `Avicii/TIM/05 - Bad Reputation.flac`: artist `Avicii feat. Joe Janiak`.
- The same Search shows *The Nights* In Library: its file's artist is plain `Avicii`, so the keys
  meet.
- `GET /api/discovery/search?q=avicii`: the *AVĪCI (01)* and *TIM* album cards have
  `in_library: true`.

Related: discovery-backlog 01 is the same credit mismatch on Playlist rows ("Avicii feat. Sandro
Cavazza" against "Avicii; Sandro Cavazza"), behind the MBID question; the preview code already
splits credits (`_CREDIT_JOINS` and `_credited` in `preview.py`). A fix probably serves both.

Open questions for triage: match on the main (first) credited artist, on any of the file's
`artists`, or on the album artist plus title? Near-misses that must not match, run against real
pairs (`docs/agents/issue-tracker.md`): "Lonely Together" by another artist, "Lonely Together
(Acoustic)", a remix credited "Avicii; Someone" on a remix single, and a song whose file credits
"Rita Ora; Avicii" when Deezer has it under Rita Ora.

## Comments

- 2026-12-25 (retro): `backend/bears/tests/modules/discovery/test_live_matching.py` (`-m live`)
  pins this: the four real pairs above are `xfail(strict=True)` and pass once fixed (then drop
  the mark); its near-misses must keep passing. The rules and pitfalls: `docs/matching.md`.
