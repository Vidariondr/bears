# 31: A kept date keeps the download's day and time

**What's wrong:** When the chosen Candidate (or the manual edit) has no year, Accept keeps the
file's own date tag as it came, e.g. `TDRC '2016-07-21 12:35:21'` from a Free Music Archive
download. Navidrome's Get Info then shows that full date and time. The time is almost certainly
when the file was made or tagged, not a release date, and Navidrome only needs the year (the year
Bears writes itself is just `2016`).

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

Found by hand at `3805847` (issue 19's manual test), targeted case "A field left blank keeps the
file's value".

Steps: open **C** (Komiku – Un desert; its file has `TDRC '2016-07-21 12:35:21'`), pick any
Candidate, **Edit manually**, empty **Year**, Accept. Open Un désert's Get Info in Navidrome.

Expected (the case): the year 2016 is kept. It is, but Get Info shows the whole download date.

User's notes:

> there is no year

(at first; on a second look:) "it shows the date 2016-07-21 + time. It's a pass, but is it needed
to have day month time?" Decision, asked after the case: **trim a kept date to the year**, like
the year Bears writes itself.

Evidence (2026-12-18), the same Accept rerun through the API
(`candidate_index: 0, tags_override: {"year": null}`):

```
.manual-env/library/Komiku/It's time for adventure/08 - Un désert.mp3
   TDRC '2016-07-21 12:35:21'
```

Navidrome's native API (`/api/song`) for the two Komiku tracks:

```
{'title': 'Le Grand Village', 'year': 2016, 'date': '2016'}        # year written by Bears
{'title': 'Un désert',        'year': 2016, 'date': '2016-07-21'}  # file's date kept
```

Notes for triage:
- This narrows "a field the Candidate leaves blank keeps the file's value" (issue 19) for the date
  only: keep the file's year, drop the rest.
- PID: no default PID expression uses the date (`docs/navidrome-pid.md`), but Bears' `_PID_FIELDS`
  maps `date`/`year` to the year, so trimming must not count as a year change when the year is
  the same.
- The Details tab's Current value already reads the year (2016), so the review page wouldn't
  change.
