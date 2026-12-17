# 17: Long tag values are cut off in the review page's Details tab

**What's wrong:** in the Details tab, long values (title, artist, album) are truncated, and
the user can't see the full text. Comparing Current and Proposed then can't tell whether the
Proposed value is right, so a user may accept the wrong Candidate.

**Blocked by:** None

**Status:** needs-triage

Seen 2026-12-17, manual test environment, commit `dbdcad4`, track `long names.mp3` (title
"An Exceptionally Long Title for a Sine Wave That Goes On and On Without Any Natural Place to
Break the Line", artist "The Extraordinarily Long-Winded Philharmonic Orchestra and Choir of
Somewhere Far Away").

The user's ideas to weigh in triage: Proposed under Current instead of side by side (a vertical
layout), or another way to show the whole value.

- [ ] Every Current and Proposed value in Details can be read in full, at desktop and phone width

## Comments

> *From manual testing (issue 10), regression case "Long names"; result: feels wrong. User's
> note:*
> "in the details tab, I can't see the full text. It might be the wrong pick since I can't see
> the whole thing. Maybe Proposed should be under Current instead? Vertical layout? Maybe another
> solution?"
