# 26: There's no way to set the disc number by hand

**What's wrong:** The manual edit form has Title, Artist, Album, Album artist, Track and Year,
but no Disc (`ManualFormState` in `frontend/src/modules/importer/tagFields.ts`). Disc number is
part of Navidrome's track PID and of a multi-disc album's identity, so a user can't fix it or
set it. The standing regression case "PID-impact warning protects the seeded favorite" and issue
22's manual cases 3 and 4 tell the tester to set the disc number by hand, which can't be done.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

Found by hand at `fa8dc51` (issue 22's manual test, cases 3 and 4).

Steps (case 3): Accept **E** from its AcoustID Candidate, copy its library file back into the
import folder, open the copy, take the same Candidate, set the disc number to 2 by hand, Replace.

Expected: before anything is written, Bears warns that the change breaks Navidrome's link to the
track.

User's note (cases 3 and 4):

> there is no way to set disc number

Questions for triage:
- Add a Disc field to the manual edit form (and the tag comparison), or rewrite the PID
  regression case to change a PID field the form has? Note that title and track also change the
  library path, so they don't land on the existing file.
- Once there is a way, re-run issue 22's manual cases 3–5.

- [ ] The disc number can be set by hand before Accept, and Accept writes it
- [ ] The PID-impact regression case can be followed as written

> *From manual testing (issue 15, commit `76bccac`), regression cases "PID-impact warning
> protects the seeded favorite" (open The Oscillators – Pure Tone, set its disc number to 2 by
> hand, Replace) and "Disc number can be set by hand". Still seen (this issue isn't fixed yet).
> User's notes:*
> "can't set disc number by hand. There is an issue for that already"
> "the issue isn't done, so there isn't a disc field"

## Comments

> *From manual testing (issue 18, commit `52d727b`),
> regression cases "PID-impact warning protects the seeded favorite" and
> "Disc number can be set by hand" (open The Oscillators – Pure Tone; expected: a Disc field next
> to Track in the manual edit form). Still seen; `FORM_FIELDS` in
> `frontend/src/modules/importer/tagFields.ts` has no disc. User's notes (fail):*
> "no way to change disc in the edit manually"
> "still no disc field"
