# 15: A weak text-search hit renames a tagged track in the Incoming list

**What's wrong:** a fully tagged Incoming track is listed under a different song's title.
`IncomingList` shows the selected Candidate's title, which defaults to the first Candidate. A
text-search hit (0.5) always outranks the file's own tags (tags-only Candidate, 0.1), even when
the hit is plainly a different song. In the manual test environment, **The Oscillators – Pure Tone**
(a byte-for-byte copy of a library track) is listed as iTunes' "Pure Wave Motion".

That also hides "already in library": the collision check uses the *selected* Candidate's library
path, so with the wrong song selected, Replace and the PID-impact warning are never offered.

**Blocked by:** None

**Status:** needs-triage

Seen 2026-12-17, manual test environment, commit `dbdcad4`, real Candidate sources. Candidates
for `The Oscillators - Pure Tone.mp3`: `itunes 'Pure Wave Motion' 0.5`,
`deezer '4 Hz Theta Waves (Binaural Beats)' 0.5`, `tags-only 'Pure Tone' 0.1`. The smoke check
can't see this, because its fake search hit copies the query.

Open questions for triage: should the file's own complete tags rank above a search hit whose
title or artist doesn't match them? Should "already in library" be checked against the file's
own tags as well as the selected Candidate?

- [ ] A tagged file whose search hits don't match its tags is listed under its own title
- [ ] A byte-for-byte copy of a library track is recognisable in the list and reaches Replace

## Comments

> *From manual testing (issue 10), regression cases "Already in library → Replace" and
> "PID-impact warning protects the seeded favorite", step: open The Oscillators – Pure Tone.
> User's note (both):*
> "there is no Pure Tone in the incoming"
>
> *From manual testing (issue 14, commit `d9e137c`), regression case "Tagged tracks keep their
> own title in the list", step: look for The Oscillators – Pure Tone in the Incoming list;
> expected: listed as "Pure Tone". Still seen (this issue isn't fixed yet). User's note:*
> "it still shows as Pure Wave Motion in the Incoming list. But that's because the Pure Wave
> Motion is the highest rated candidate. I don't know if the Incoming should show the highest
> rated candidate or not."
