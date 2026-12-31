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

## Jobs and shared state

A job's stored state reaches a terminal value (done, failed with its error) on every exit path,
not only the ones its per-item `try` covers; a state left "running" blocks the next start for
good. A job meant to survive a restart resumes from its stored progress and re-checks anything
the user could have changed in between (a library path now taken). State that both requests and
a job write is guarded against a write made from a stale read: a version column
(`importer/album_state.py`) or a refusal while the job runs. Album-review's Accept album shipped
all three gaps, caught only in review: a cover failure left it "running", and with
`expire_on_commit=False` its stale copy of `state_json` wiped a Take out made mid-run.

## User-facing copy

UI text speaks to the user in plain words about what happens to *their* music: "Replacing it is safe: favorites, ratings and playlists carry over", not "priority field present and untouched".

Internal names stay out of visible text: service names (AcoustID, MusicBrainz), Navidrome PID field names, status values, and capitalised `GLOSSARY.md` terms ("Candidate"). Put technical detail in a tooltip, a log line, or the API response instead. `scripts/check-glossary-copy` (pre-commit) fails on a backend message for the user (an `HTTPException` detail, the message of an exception whose docstring says it's for the user, the return of a function whose docstring says it "returns a warning for the user") that contains a `GLOSSARY.md` term not marked `_UI label_: yes`, or an `IncomingStatus` value as a word; mark a site that's fine (a plain-English "error", an industry term) with `# copy-ok: <why>`.

Raw exception text is technical detail too: log it, and give the user a plain message (an `HTTPException.detail`, an Accept `warning`). An exception whose message is written as user copy says so in its docstring. `scripts/check-exception-text` (pre-commit) fails on a string built from a caught exception outside a log call; mark a site that's fine with `# exc-text-ok: <why>`.

- Exception: industry terms the user already knows from other music software (ReplayGain, FLAC, Opus) are fine in visible text, even when they are also `GLOSSARY.md` terms.
- Exception: a `GLOSSARY.md` term marked `_UI label_: yes` (decided with the maintainer, e.g. "Separate artists") is the label to use.
- Exception: cover tiles and cover captions name the service a cover comes from ("From iTunes", "Cover Art Archive") on purpose; the user asked to see each cover's source.

## A tightened matching rule names its real pair

A finding that makes a matching or normalising rule stricter (fewer things match) quotes a real
pair it stops matching wrongly, from real music files or a live service response, and the pair it
keeps matching. A spec line read strictly is not enough on its own. Discovery's review made the
recording MBIDs decide whenever both sides had one, from the spec's wording alone; the same song
carries different MBIDs in the user's files and in ListenBrainz, so their own tracks stopped
showing "In Library".

## The PID check sees what gets written

A Navidrome PID verdict (`bears.core.pid`, `replacement_pid_impact`, the Library's PID prompt) is
computed from the same tags the edit then writes, cleared fields included. A change to what an
edit or Accept writes changes what its PID check is given, in the same diff. Issue 01: Accept
began clearing a Library Candidate's Release ids while the check still assumed the file kept
them, so the warning described tags that were never written.

## Frontend effects and late results

An effect's cleanup leaves its element usable for a remount: in development `<StrictMode>`
mounts, cleans up and mounts again on the same DOM node, and React doesn't restore an attribute
whose prop didn't change. The smoke check runs the production build, so only review sees this.
An async result that writes page state (a poll's refresh, a background fetch) is dropped when a
newer local write landed while it was in flight. #38's `AudioPlayer` cleanup removed `src`, so
every player said "Preview not available" under `scripts/dev`; #40's row refresh could put back a
proposal the user had just linked. Both were caught only in review.
