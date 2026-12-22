# 41: Warn when the cover a track will get isn't square

**What's wanted:** the review page warns when the cover going onto the track isn't square, e.g.
a video thumbnail embedded by a YouTube download, so the user can pick a Candidate's cover
instead.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

## Found at /manual-test

Commit tested: `24496dd`. Case "Mis-tagged title is corrected on Accept, blank Proposed values
are kept": Accept **07 - Crazy.mp3** (2WEI) from its Deezer Candidate. Result: pass. The user's
note:

> the importer should warn when the cover is not square

## Evidence

The seeded source `test_music/2WEI/Sequels/07 - Crazy.mp3` has an embedded front cover of
1280 × 720 (28709 bytes), and the accepted `.manual-env/library/2WEI/Sequels/00 - Crazy.mp3` has
the same bytes: Bears kept the file's own cover (`chosen_cover: null`). Its Candidates offered
square ones: Cover Art Archive `front-1200` for release `88a8a603-5644-414f-88e8-d15a89b58f6f`
(1200 × 1200), iTunes 1200 × 1200, Deezer 1000 × 1000.

(The `00 -` file name is issue 38's known symptom.)

Open questions for triage: how far off square counts (a 1000 × 990 scan shouldn't warn)? A
warning only, or prefer a square Candidate cover by default?
