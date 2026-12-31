# Issue tracker: GitHub Issues

Issues for this repo are GitHub Issues on `Vidariondr/bears`, read and written with `gh` (in
the dev shell, see "Signing in" below). Anyone files them: strangers, the maintainer and agents
alike. There is no second backlog. Specs and maps stay versioned markdown in `docs/specs/`.
Before the cut (launch 17, 2026-12-29) issues were markdown files under `.scratch/`; closed ones
live in git history there, open ones were recreated on GitHub with a line naming their old path.

## Signing in, and pushing

`gh` is only in the dev shell, so the maintainer signs in once (the `!` runs it in the session):

    ! nix develop --quiet --option warn-dirty false -c gh auth login -s workflow

The `workflow` scope is what lets a push change `.github/workflows/`; without it GitHub refuses
the push at the end ("refusing to allow an OAuth App to create or update workflow"). A login
missing it gets it with `gh auth refresh -h github.com -s workflow`, the same way.

The `github` remote is HTTPS with no credential helper of its own, so a push goes through `gh`:

    nix develop --quiet --option warn-dirty false -c \
      git -c credential.helper= -c 'credential.helper=!gh auth git-credential' push github main

A workflow run ending in `startup_failure` has no jobs, and its reason is in no API (no check
run, no annotation): it's only on the run's page, which the public repo serves without a login:

    curl -sL https://github.com/Vidariondr/bears/actions/runs/<id> \
      | sed 's/<[^>]*>/\n/g' | grep -v '^\s*$' | grep -A3 '^Annotations$'

Pass `-R Vidariondr/bears` to `gh` when the shell isn't in the repo. In zsh a command kept in a
variable doesn't split into words: put several dev-shell commands in one `bash -c '...'` or a
script file.

## Conventions

- An issue's title says what is wrong or wanted, in the user's words where there is a user.
  Its body follows the old file's shape: what to build or what happens, the evidence, then
  `## Agent Brief` when it's `ready-for-agent`
- Labels, not body lines, carry its state, category and area: one state label, `bug` or
  `enhancement`, one area label (`triage-labels.md`). A built issue not yet tried by hand stays
  open with `manual-check-pending` and no state label; `/manual-test` closes it. So the commit
  that builds it says `Refs #<n>` (a `Fixes #<n>` would close it on push) and the label goes on
  then; `Fixes #<n>` is for an issue with nothing to try by hand (a test-only or tooling fix)
- `Blocked by: #12, #14` as its own line near the top of the body says what it waits on;
  `scripts/issues` reads that line
- A spec's build slices are issues that link back to `docs/specs/<feature>.md`, with the
  slice's number in the title (`album-review 03: ...`), so the spec's table can name them
- The spec is `docs/specs/<feature-slug>.md` (a map: `docs/specs/<feature-slug>-map.md`)
- An open question for the user is a `needs-info` issue, so `scripts/issues` lists it. "Old
  Playlists stay after a username change" lived only in CLAUDE.md's prose and was found only
  by grepping
- Discussion goes in the issue's comments (`gh issue comment <n> --body-file <file>`); the
  Agent Brief is a comment too, the latest one being the contract. Every comment an agent
  posts during triage starts with the triage skill's disclaimer line
- An issue number in this file's examples below ("Issue 13", "issue 28") is an old `.scratch`
  one, `importer-backlog` unless the folder is named, findable in git history before the cut.
  A new issue is named `#n`
- When an issue relies on how a third-party image, service or API behaves (default user, folder
  ownership, response shape), check it while writing the issue (`docker image inspect`, one
  request) and quote the evidence in the issue. Issue 13 assumed Navidrome and slskd would run
  fine under `user:`; both run as root by default and crashed on first start
- The same goes for the repo's own material an issue names (a test case, a command, a file, a
  function): open it while writing the issue and quote what it says; when the issue removes or
  replaces it, also say what it is used for now. Issue 28 said a regression case used `ffprobe`;
  that was a different case, caught only at triage. Issue 27 asked for a command to replace the
  hand test's native-API steps, which were also used for years and dates the command doesn't
  print. Issue 20 listed genre among the track modal's fields, "every tag Bears writes";
  `TrackTags` had no genre field, so the modal had nothing to show until review added it (P8)
- A breakpoint is named by its Tailwind prefix and width, with what the app changes there (`md`,
  768px: the side rail becomes the top bar). Issue 17 said "the app's existing small breakpoint";
  `sm` (640px) and `md` both fit, and the choice came back as a review question
- Before marking an issue `ready-for-agent`, read its acceptance criteria against each other
  and settle any conflict in the brief, especially among time limits, retries and fallbacks.
  Issue 16 asked for both "survives a timeout" (retry once) and "gives up after ~5 s", which a
  10 s client timeout can't both meet; the implementer picked one and review flagged the other
- A brief whose behaviour depends on a measurement the implementer still has to make lists its
  expected outcomes and says what to do when the result fits none of them. Each sighting it
  cites as evidence gets its cause confirmed one by one. Issue 25's two outcomes for the album
  ("keeps its id" / "new id, stars lost") both missed: the album got a new id and its star
  moved with it. And issue 18's sighting, filed as the same bug, had another cause (issue 32)
- A brief that defines a matching or normalising rule lists near-misses that must *not* match,
  next to the cases that must. Issue 01's "drop bracketed or dashed suffixes" named "Doolittle
  Live" but not "Vol. 1" against "Vol. 2"; its rule matched those, caught only in review. The
  rule is also run against real pairs before the issue is `ready-for-agent`: tracks from
  the maintainer's own music against the live service's entry for the same song, with each hit and miss
  quoted in the brief. Discovery's "In Library" rule ("recording MBID first, otherwise artist +
  title") missed the user's own "Without You": the file's MBID `5e4fa98a…` and ListenBrainz's
  `079ee901…` differ for the same song, found only when tested by hand. A spec that reuses a rule
  ("the Playlist rule without the MBID step") runs it again on its own service's pairs:
  Discovery Search's skipped that, and "Avicii; Rita Ora" against Deezer's "Avicii" reached
  the hand test (discovery-backlog 06). Every rule, its real pairs and the pitfalls seen so far:
  `docs/matching.md`. An issue that leaves the real pairs to its implementer ("ask the user
  for some") isn't `ready-for-agent` yet: ask the user for the material at triage. Album-review
  02 did that, and its run found two misses and a Deezer search gap after the code was written
  (importer-backlog 44–46). A brief
  that constrains tests says whether it means its own tests or the whole suite: issue 24's "tests
  never read the developer's real `.env`" was kept for its new tests, while the rest of the suite
  started reading it
- A brief names the behaviour to test, not the test's place. Issue 25 asked for frontend tests
  of the warning text, which meant a second copy of backend strings; review undid it by
  having the backend send the text

## When a skill says "publish to the issue tracker"

`gh issue create --title "<title>" --body-file <file> --label <state> --label <category>
--label <area>`. Write the body to a file in the job's temp folder first, so quoting can't
mangle it. A new issue from an agent starts at `needs-triage` unless the maintainer said
otherwise.

## When a skill says "fetch the relevant ticket"

`gh issue view <n>`, then `gh issue view <n> --comments`: in a shell without a terminal (an
agent's), `--comments` prints the comments alone, and nothing on an issue with none. The user
will normally pass the number (`#42` or `42`).

## Wayfinding operations

Used by `/wayfinder`. The **map** is a file with one **child** issue per ticket.

- **Map**: `docs/specs/<effort>-map.md` (the Notes / Decisions-so-far / Fog body).
- **Child ticket**: a GitHub issue titled `<effort> NN: <question>`, numbered from `01`, with
  the question in the body, labelled `wayfinder:<type>` (`research`/`prototype`/`grilling`/
  `task`). The map lists each child as `#n`.
- **Blocking**: a `Blocked by: #n, #n` line in the child's body. A ticket is unblocked when
  every issue it names is closed.
- **Frontier**: the open children (`gh issue list --label wayfinder:<type> --search
  "<effort> in:title"`) that are unblocked and unassigned; first by number wins.
- **Claim**: assign it before any work (`gh issue edit <n> --add-assignee @me`).
- **Resolve**: post the answer as a comment headed `## Answer`, close the issue, then append a
  context pointer (gist + `#n`) to the map's Decisions-so-far.
