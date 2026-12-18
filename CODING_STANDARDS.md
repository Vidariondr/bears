# Coding standards

Judgement calls for review. Anything mechanical is enforced by `.githooks/pre-commit` instead.

## Test coverage claims

An acceptance criterion counts as untested only after a search of all of
`backend/bears/tests/` finds no test for it. Name the test that covers it, or quote the search
that found none: a test outside the diff covers a criterion as well as a new one does.

## Every UI state a spec names is reachable

For each state, case or layout the spec says the review page shows (often worded "only after
hand-editing", "when the user ..."), trace it from the user's input to the component that renders
it: the value has to arrive as a prop or state, not only exist somewhere else on the page. A state
whose input the rendering component never receives is missing, however complete its rendering
code looks. Issue 20: the tag comparison drew the "pills below" case, but never got the manual
edit form's values, the only way to reach it.

## User-facing copy

UI text speaks to the user in plain words about what happens to *their* music: "Replacing it is safe: favorites, ratings and playlists carry over", not "priority field present and untouched".

Internal names stay out of visible text: service names (AcoustID, MusicBrainz), Navidrome PID field names, status values, and capitalised `GLOSSARY.md` terms ("Candidate"). Put technical detail in a tooltip, a log line, or the API response instead.

Raw exception text is technical detail too: log it, and give the user a plain message (an `HTTPException.detail`, an Accept `warning`). An exception whose message is written as user copy says so in its docstring. `scripts/check-exception-text` (pre-commit) fails on a string built from a caught exception outside a log call; mark a site that's fine with `# exc-text-ok: <why>`.

- Exception: industry terms the user already knows from other music software (ReplayGain, FLAC, Opus) are fine in visible text, even when they are also `GLOSSARY.md` terms.
- Exception: a `GLOSSARY.md` term the issue's Agent Brief names as a UI label (decided with the maintainer at triage, e.g. "Separate artists") is the label to use.
- Exception: cover tiles and cover captions name the service a cover comes from ("From iTunes", "Cover Art Archive") on purpose; the user asked to see each cover's source.
