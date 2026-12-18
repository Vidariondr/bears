# 05: `scripts/manual-env cases` prints the regression list without open issues' cases

**What to build:** `/manual-test` step 2 copies every case from `docs/manual-test-cases.md` into
`.manual-env/TEST-CASES.md`, leaving out each case whose issue is still open (its `Status:`
isn't `resolved`), and names those in a "Not tested, issue still open: …" line. The agent does
this by hand. The work is mechanical: read the issue number each case names, read that issue's
`Status:`, then copy or skip the case. A `cases` subcommand would print the filtered list, with
the "Not tested" line and each case's `Result:` / `Notes:` lines already added. The skill's
step 2 would then run it instead of copying by hand.

**Blocked by:** None

**Status:** needs-triage

- [ ] `scripts/manual-env cases` prints every case from `docs/manual-test-cases.md` in the
  `TEST-CASES.md` shape (`##` title, steps, expected, `Result:` and `Notes:`), leaving out each
  case whose issue file's `Status:` isn't `resolved`
- [ ] It prints one line naming the cases it left out, and their issues
- [ ] A case that depends on an issue without being about it says so in a form the command can
  read. Today, "PID-impact warning protects the seeded favorite" needs issue 26's Disc field but
  doesn't name issue 26. Decide the form (e.g. `(needs issue 26)`) and add it to that case
- [ ] `.claude/skills/manual-test/SKILL.md` step 2 runs the command for the regression list

## Comments

Found in the retro after issue 17. Copying the list by hand took about four calls: an awk
script, a hand-made list of case titles to skip (open issues 25, 26, 29, 30 and 31), and two
rounds of blank-line fixes. The PID-impact case was left out on judgement, because it names no
issue.
