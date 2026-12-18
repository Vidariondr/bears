# 30: A blank Proposed value doesn't say the file's value is kept

**What's wrong:** In the Details tab, a field the Candidate has no value for shows "—" under
Proposed (on Accept), even when the file has one. Accept leaves such fields untouched
(`core.tags.write_tags` only writes fields that are set), so the file's year or track number
survives, but the table reads as if it would be blank. The user couldn't tell.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

Found by hand at `76bccac` (issue 15's manual test), regression cases "Identified track gets year
and track number" and "Mis-tagged title is corrected on Accept".

Steps: *(AcoustID)* open **E** (`audio 0001.mp3`, no tags) and **C** (Un désert); look at the
AcoustID Candidate's Proposed values in the Details tab.

Expected: besides title, artist and album, the AcoustID Candidate proposes the release's year and
the track number on that release. Accept writes them.

User's notes:

> I think it's a pass. It shows blank for track and year, but I think it's because it's the same
> as the one in the file? Not intuitive

> I don't know which one MB provides since Proposed doesn't have year.

The blank year and track themselves are issue 18 (AcoustID Candidates don't carry them yet);
this issue is the display: "—" doesn't distinguish "kept as it is" from "will be empty". Check
against issue 19, which changes what Accept clears.

- [ ] A Proposed cell the Candidate leaves unset says the file's current value is kept

## Comments

> *From manual testing (issue 18, commit `52d727b`),
> regression case "A blank Proposed value says the file's value is kept"
> (open B, pick a Candidate with no year or track, look at the Details tab). Still seen (this
> issue isn't fixed yet). User's note (fail):*
> "issue probably still up. You need to check whether the issue is still up before giving me this test case"
