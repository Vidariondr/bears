# 14: /manual-test hands the user only what the change could have broken

**What to build:** The user, after launch 10's run (2026-12-28): "It's starting to take a really
long time to test. We should probably scale it back, either automate the tests, or drop them. I
should only manually test things that could have broken after the changes not every regression
case that's ever been there. Some things were tested 10 times by now."

Today `.claude/skills/manual-test/SKILL.md` step 2 puts **the whole regression list** in every
run: "The regression list: the rest of the output of `scripts/manual-env cases`", which prints
every case in `docs/manual-test-cases.md` (58 `##` cases; launch 10's run handed over 55). Launch
10's run took long enough that most of it was marked pass without being exercised: Bears' log
for that run shows 4 Accepts, a Reject and its Undo, and no Library edit, Trim or Download
request, though Library, Audio editor and Downloader cases were all marked pass.

Open for triage:
- **Pick by the diff.** The run gets the targeted cases plus only the regression cases whose
  area the diff touches (by module path: `modules/importer/` → importer cases, `core/tags.py` or
  `core/pid.py` → every PID/tag case, ...). How does a case declare its area: a tag on its
  heading, or the section it sits in? `scripts/manual-env cases --since <commit>` could do the
  filtering, so the skill doesn't judge it by hand.
- **Automate what's mechanical.** Many cases check an API result or a file's tags, not a
  look or a feel (Accept writes these tags, Reject moves the file, Replace keeps the Navidrome
  id). Those can become tests against the real manual env (a `pytest -m manual_env` run of
  Bears + Navidrome, opt-in like `-m live`), leaving by hand only what needs eyes: layout,
  wording, how a flow feels, the audio player.
- **Retire the settled ones.** A case that passed N runs in a row with no change in its area
  could drop out (or become automated first). Is a pass count kept per case (its `Result:`
  history isn't stored today: `TEST-CASES.md` is overwritten by each `up`)?
- A Navidrome version bump (launch 10) touches no Bears code: which cases does it select?
  Probably the ones `docs/navidrome-pid.md` rests on (retag, move, star, playlist, rescan).

**Blocked by:** None

**Status:** needs-triage

**Category:** enhancement
