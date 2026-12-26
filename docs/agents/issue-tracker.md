# Issue tracker: Local Markdown

Issues and specs for this repo live as markdown files in `.scratch/`.

## Conventions

- One feature per directory: `.scratch/<feature-slug>/`
- The spec is `.scratch/<feature-slug>/spec.md`
- Implementation issues are one file per ticket at `.scratch/<feature-slug>/issues/<NN>-<slug>.md`, numbered from `01`, never a single combined tickets file
- Triage state is recorded as a `Status:` line near the top of each issue file (see `triage-labels.md` for the role strings)
- An open question for the user is a `needs-info` issue in the feature's folder, so
  `scripts/issues` lists it. "Old Playlists stay after a username change" lived only in
  CLAUDE.md's prose and was found only by grepping
- An issue built but not yet tried by hand says so in its status:
  `resolved (implemented <date>; manual check pending)`; `/manual-test` drops the note
- Comments and conversation history append to the bottom of the file under a `## Comments` heading;
  when an `## Agent Brief` follows `## Comments`, a new comment goes at the end of `## Comments`,
  just before the brief
- When an issue relies on how a third-party image, service or API behaves (default user, folder
  ownership, response shape), check it while writing the issue (`docker image inspect`, one
  request) and quote the evidence in the issue. Issue 13 assumed Navidrome and slskd would run
  fine under `user:`; both run as root by default and crashed on first start
- The same goes for the repo's own material an issue names (a test case, a command, a file, a
  function): open it while writing the issue and quote what it says; when the issue removes or
  replaces it, also say what it is used for now. Issue 28 said a regression case used `ffprobe`;
  that was a different case, caught only at triage. Issue 27 asked for a command to replace the
  `/manual-test` skill's native-API steps, which were also used for years and dates the command
  doesn't print. Issue 20 listed genre among the track modal's fields, "every tag Bears writes";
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
  `test_music/` against the live service's entry for the same song, with each hit and miss
  quoted in the brief. Discovery's "In Library" rule ("recording MBID first, otherwise artist +
  title") missed the user's own "Without You": the file's MBID `5e4fa98a…` and ListenBrainz's
  `079ee901…` differ for the same song, found only at `/manual-test`. A spec that reuses a rule
  ("the Playlist rule without the MBID step") runs it again on its own service's pairs:
  Discovery Search's skipped that, and "Avicii; Rita Ora" against Deezer's "Avicii" reached
  `/manual-test` (discovery-backlog 06). Every rule, its real pairs and the pitfalls seen so far:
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
- An issue whose symptom a case in `docs/manual-test-cases.md` checks names itself in that case,
  in the same commit ("(issue 38: it landed at `00 - Le Grand Village.mp3`)"), so
  `scripts/manual-env cases` leaves the case out until the issue is resolved. Issue 38 was filed
  while building issue 30 with the "Accept" case's `00 - …` path as its symptom; the case didn't
  name it, and the next `/manual-test` came back with a fail for a known bug. A bare "issue 38"
  means `.scratch/importer-backlog/issues/`; an issue in any other folder is named with it,
  "issue library-backlog 02"

## When a skill says "publish to the issue tracker"

Create a new file under `.scratch/<feature-slug>/` (creating the directory if needed).

## When a skill says "fetch the relevant ticket"

Read the file at the referenced path. The user will normally pass the path or the issue number directly.

## Wayfinding operations

Used by `/wayfinder`. The **map** is a file with one **child** file per ticket.

- **Map**: `.scratch/<effort>/map.md` (the Notes / Decisions-so-far / Fog body).
- **Child ticket**: `.scratch/<effort>/issues/NN-<slug>.md`, numbered from `01`, with the question in the body. A `Type:` line records the ticket type (`research`/`prototype`/`grilling`/`task`); a `Status:` line records `claimed`/`resolved`.
- **Blocking**: a `Blocked by: NN, NN` line near the top. A ticket is unblocked when every file it lists is `resolved`.
- **Frontier**: scan `.scratch/<effort>/issues/` for files that are open, unblocked, and unclaimed; first by number wins.
- **Claim**: set `Status: claimed` and save before any work.
- **Resolve**: append the answer under an `## Answer` heading, set `Status: resolved`, then append a context pointer (gist + link) to the map's Decisions-so-far in `map.md`.
