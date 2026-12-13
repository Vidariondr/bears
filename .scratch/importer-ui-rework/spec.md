# Spec: Importer review rework

Status: ready-for-agent

## Problem Statement

Reviewing Incoming tracks in the importer is awkward and, in places, misleading:

- Candidates are picked from a cramped dropdown that shows only "source: title — artist", so
  comparing them (album, year, cover, whether they add to an Existing album) means flipping
  through the dropdown one entry at a time.
- Every Incoming track is a fully expanded card stacked on the page; the page feels cramped and
  there is no notion of "the one I'm working on now".
- Incoming tracks that are still being matched, or whose matching crashed, are invisible. A
  newly dropped file looks ignored for up to ~30 seconds, and a file that errored never shows
  up at all.
- Once an Incoming track is accepted or rejected it vanishes. There is no record of what was
  imported where, and no way to undo a mistaken Reject.
- Reject doesn't actually do anything to the file: it stays in the import folder and the
  watcher picks it up again within one poll, so the rejected track comes straight back.
- There is no way to listen to an Incoming track before deciding, which is the only real way
  to tell whether a download is the right song or a bad rip.
- The "adds to Existing album" hint (the thing most worth seeing) is a small line of text,
  and silently stops working if the library layout template is changed.
- When a track already exists at the target library path, the user only finds out after
  clicking Accept, via a generic browser `confirm()` popup. Worse, the Navidrome PID check
  behind that popup is blind to MusicBrainz IDs, so with the default PID expression it misses
  real PID changes and blocks harmless ones.

## Solution

A reworked importer review page built as a list + detail layout, backed by a handful of
backend changes:

- A compact list of Incoming tracks on the left (cover, title or filename, state). Errors
  first, then Incoming tracks awaiting review oldest-first, then ones still being matched,
  showing the current matching step as text ("Fingerprinting…", "Searching iTunes…").
- Selecting an Incoming track opens a detail panel: an audio player, a scrollable list of
  Candidates (cover, title/artist/album, year/track, source, confidence, Existing album badge),
  a current-vs-proposed tag comparison, and the actions. Accept or Reject auto-advances to the
  next Incoming track awaiting review.
- Manual search sits at the bottom of the Candidate list (empty box, not prefilled); its
  results are appended to the same list.
- "Edit manually" remains a form seeded from the selected Candidate that ends in
  "Save & Accept". Editing means committing.
- An Incoming track with no real Candidate (only the tags-only/filename fallback) gets a clear
  "No match found" state that puts manual entry and search front and centre.
- An Incoming track whose matching errored shows the error, with Retry and Reject.
- Existing album support is upgraded: it honours the layout template, the panel lists the
  tracks already in that album folder, and it warns when the track number is already taken.
- If a file already exists at the target library path, an inline "already in your library"
  warning (with the PID verdict) is shown before Accept, and Accept still asks for an explicit
  confirmation ("Replace anyway").
- Reject means "wrong file": the file is moved out of the import folder into a rejected area,
  kept 7 days, then deleted. A collapsible "Recently handled" section lists the last 7 days of
  accepted (final tags + library path) and rejected Incoming tracks, with Undo on rejected
  ones.
- The PID check is fixed first, via a new core tags module, so the warnings above can be
  trusted.

## User Stories

1. As a user, I want to see every Incoming track as a compact row in a list, so that I can see at a glance how much is waiting for me.
2. As a user, I want to click an Incoming track and see its full review in a detail panel, so that I can focus on one track at a time without a cramped page.
3. As a user on a phone, I want the detail panel to stack under the list, so that the importer is usable on a small screen.
4. As a user, I want errored Incoming tracks at the top of the list, so that problems are never buried.
5. As a user, I want Incoming tracks awaiting review sorted oldest first, so that a downloader batch is reviewed in the order it arrived.
6. As a user, I want Incoming tracks still being matched shown at the bottom of the list, so that I know Bears has noticed a file I just dropped in.
7. As a user, I want a still-matching Incoming track to show its current step as text (e.g. "Fingerprinting…", "Searching Deezer…"), so that I can tell it's progressing rather than stuck.
8. As a user, I want the next Incoming track awaiting review to open automatically after I Accept or Reject, so that I can work through a batch without extra clicks.
9. As a user, I want all Candidates shown as a scrollable list of rows, so that I can compare them side by side instead of flipping through a dropdown.
10. As a user, I want each Candidate row to show cover art, title, artist, album, year, track number, source and confidence, so that I can judge it without selecting it.
11. As a user, I want clicking a Candidate row to select it and update the tag comparison, so that I can see exactly what accepting it would write.
12. As a user, I want a Candidate that would add to an Existing album to carry a prominent badge ("Adds to Doolittle — 8 tracks already"), so that I can keep my albums together.
13. As a user who has customised the library layout template, I want the Existing album detection to follow my template, so that the badge doesn't silently disappear.
14. As a user, I want to see the list of tracks already in the Existing album, so that I can spot gaps and duplicates before accepting.
15. As a user, I want a warning when the selected Candidate's track number is already taken in the Existing album, so that I don't overwrite or duplicate a track by accident.
16. As a user, I want the Candidate list order to stay stable when search results are added, so that the Candidate I selected never silently changes.
17. As a user, I want a search box at the bottom of the Candidate list, so that I can look for a better Candidate when none of the automatic ones fit.
18. As a user, I want the search box to start empty, so that I type exactly the query I want rather than editing a guess.
19. As a user, I want search results appended to the Candidate list (deduplicated), so that automatic and manual Candidates are compared in one place.
20. As a user, I want the newly found Candidates to be easy to spot after a search (first new one selected), so that I can see what the search added.
21. As a user, I want a current-vs-proposed tag comparison with changed fields highlighted, so that I know exactly what Accept will change in the file.
22. As a user, I want an "Edit manually" form seeded from the selected Candidate that ends in "Save & Accept", so that I can fix a detail and commit in one step.
23. As a user, I want an Incoming track with no real Candidate to show "No match found" with manual entry and search front and centre, so that I'm guided to the only things that can help.
24. As a user, I want an Incoming track whose matching crashed to show the error message, so that I know why it isn't reviewable.
25. As a user, I want a Retry action on an errored Incoming track, so that a transient failure (network, API outage) doesn't require restarting Bears or re-dropping the file.
26. As a user, I want to Reject an errored Incoming track, so that I can clear out junk files Bears can't read.
27. As a user, I want to play an Incoming track in the detail panel, with play/pause and a seek bar, so that I can confirm it's the right song and not a bad rip before deciding.
28. As a user, I want a clear "preview not available" message for formats the browser can't play (AIFF), so that I'm not left with a silent broken player.
29. As a user, I want Reject to mean "this is the wrong file", so that the button has a clear purpose (wrong song, bad rip).
30. As a user, I want a rejected Incoming track moved out of the import folder, so that it doesn't come straight back for review.
31. As a user, I want rejected files kept for 7 days before being deleted, so that a mistaken Reject is recoverable.
32. As a user, I want a Reject tooltip ("Not the right song, or a bad rip"), so that I understand what rejecting means.
33. As a user, I want a collapsible "Recently handled" section listing the last 7 days of accepted and rejected Incoming tracks, so that I can see what happened recently.
34. As a user, I want each accepted entry in Recently handled to show the final tags written and the library path it went to, so that I can find where a track ended up.
35. As a user, I want accepted entries from before this change to show "details not recorded", so that missing history is explicit rather than wrong.
36. As a user, I want an Undo action on rejected entries in Recently handled, so that a mistaken Reject puts the track back up for review.
37. As a user, I want no Undo on accepted entries, so that changes to files already in my library go through the tag editor and its PID checks instead.
38. As a user, I want an inline "This track already exists in your library at …" warning before I click Accept, so that I learn about a collision while choosing, not after.
39. As a user, I want that warning to include the specific Navidrome PID verdict ("changes title, which Navidrome uses to identify this track"), so that I understand the risk to my favorites and playlists.
40. As a user, I want Accept to still ask for an explicit "Replace anyway" confirmation when the track already exists, so that I can't overwrite a library track by missing the inline warning.
41. As a user with MusicBrainz-tagged library files, I want the PID check to see MusicBrainz IDs, so that it flags a changed MusicBrainz track ID and doesn't block a harmless title change.
42. As a user, I want inline warnings instead of a browser popup, so that the review stays in the page and readable.
43. As a user, I want the AcoustID-not-configured notice to stay visible, so that I know why matches may be weaker.
44. As a user, I want a manual rescan button to stay available, so that I can make Bears notice new files immediately.
45. As a user, I want the page to keep refreshing on its own, so that newly matched Incoming tracks appear without reloading.

## Implementation Decisions

Work is split into four slices, each committed separately and each leaving the app working:

**Slice 1 — Core tags module and PID fix**

- New deep module in core owning a file's tags in one vocabulary: read tags (including
  `musicbrainz_trackid` / `musicbrainz_albumid`), write tags (including the ID3 TXXX / MP4
  freeform registration currently done in the importer), and compute PID impact of a proposed
  tag set against a file's current tags using the configured PID expression. Interface roughly:
  read(path) → tags, write(path, tags), pid_impact(path, proposed tags) → verdict.
- The importer's matcher and accept path use this module; the three hand-written field-name
  translations (matcher's read, service's write mapping, accept's "proposed" dict) are removed.
- The core module is the single place the PID rule is enforced for tag writes, so the future
  tag editor reuses it rather than copying the importer.
- WAVE/AIFF keep the existing limitation (no easy tag wrapper); the module must surface that
  as an explicit error mode rather than a silent no-op.

**Slice 2 — Reject semantics, history data**

- Reject moves the Incoming track's file into a rejected area inside the import folder (a
  dot-directory, e.g. `.rejected/`), which the watcher ignores. Rejected files older than 7
  days are deleted by the watcher's periodic poll.
- New Undo-reject action: moves the file back into the import folder and makes it reviewable
  again (re-matching it is acceptable).
- Fixes the existing bug where a rejected file still in the import folder is re-detected on the
  next poll (the watcher only skips non-terminal rows and still remembers the file's size).
- Schema change on the Incoming track's table: store the final tags actually written and the
  library path on Accept; store the rejected-area location on Reject. Alembic migration;
  existing rows get nulls ("details not recorded").
- New list endpoint (or filter) for Recently handled: accepted + rejected Incoming tracks from
  the last 7 days.

**Slice 3 — Backend support for the new UI**

- Matching records its current step on the Incoming track's row as it progresses
  (fingerprinting, AcoustID lookup, iTunes search, Deezer search, …). Exposed in the API.
  Text, not a percentage.
- Retry action on errored Incoming tracks: re-enqueues the match job.
- Playback endpoint: streams an Incoming track's file from the import folder with HTTP range
  support so the browser can seek. Only files belonging to a known Incoming track are served
  (no arbitrary path access).
- Existing album detection renders the album folder from the configured layout template rather
  than a hard-coded `album_artist/album` path.
- Existing album detail: the tracks already in that album folder (track number + title from
  tags, falling back to filename), and a flag when the selected Candidate's track number is
  already taken.
- "Already in library" verdict available before Accept: the target library path and the PID
  verdict (from slice 1) for the selected Candidate, so the UI can warn inline. Accept still
  returns a conflict without `force`, and the UI confirms before retrying with `force`.
- Candidate list remains append-only after initial ranking; Accept indexes into it by position.

**Slice 4 — New UI**

- List + detail layout replacing the stacked cards; detail panel stacks under the list on
  narrow screens.
- List order: error → awaiting review (oldest first) → still matching. Auto-advance to the next
  Incoming track awaiting review after Accept/Reject.
- Detail panel: audio player (play/pause, seek; "preview not available" for AIFF), scrollable
  Candidate list with Existing album badge, search box at the bottom (empty), tag comparison,
  Existing album track list and track-number warning, inline "already in library" warning with
  PID verdict, actions (Accept, Reject with tooltip, Edit manually → Save & Accept).
- "No match found" state when the only Candidates are the tags-only/filename fallbacks.
- Error state with message, Retry, Reject.
- Collapsible Recently handled section with Undo on rejected entries.
- Browser `confirm()` replaced by an in-page confirmation for "Replace anyway".
- UI wording uses the glossary: Incoming track ("incoming" where space is tight), Candidate,
  Existing album, Accept, Reject.

## Testing Decisions

- Good tests exercise external behaviour through a seam and never reach past it: they assert on
  HTTP responses, files on disk, and tags read back from real files, not on internal helper
  calls. Only the outside world is faked: metadata APIs (iTunes/Deezer/MusicBrainz/AcoustID)
  and the Navidrome rescan.
- **Seam 1 — the importer's HTTP endpoints** (primary), driven through FastAPI's test client
  with a temporary import folder and library folder, an in-memory SQLite database, and real
  tiny audio files. Covers list order and matching step, accept (final tags + library path
  stored), "already in library" verdict and the force flow, reject to the rejected area, undo,
  retry, playback streaming with range requests, and Existing album detection/track
  list/track-number warning (including a custom layout template).
- **Seam 2 — the core tags module**, tested against real audio files in each supported
  container. Includes the PID regression: an existing library file carrying a MusicBrainz
  track ID; changing the ID is flagged, changing only the title is not.
- **Seam 3 — the watcher's `poll_once`** (existing seam): a rejected file is not re-detected,
  the rejected area is ignored, and rejected files older than 7 days are deleted.
- Tiny silent audio fixtures (FLAC, MP3, M4A, OGG; ~1–2 KB each) are generated once with
  ffmpeg and committed, so the suite doesn't need ffmpeg at test time.
- Prior art: the existing importer tests (in-memory SQLite session fixture, `tmp_path` import
  and library dirs, monkeypatched metadata API clients) and the watcher tests' `poll_once`
  usage. Existing tests that stub out tag reading/writing with fake bytes should move onto the
  real fixtures where they touch tags.
- Frontend has no test suite: verified with `pnpm build` (type-check) and manual runs against a
  real Navidrome instance.

## Out of Scope

- Fuzzy Existing album matching (e.g. "Doolittle" vs "Doolittle (Special Edition)").
- Grouping several Incoming tracks into an album and reviewing them as one unit.
- Replacing a library track by copying tags from the existing library file.
- The downloader reacting to a Reject (redownload or manual download search) — the importer
  only needs to leave a usable trail (the rejected area / row state) for it later.
- Keeping the whole library indexed in the database (or querying Navidrome's index) instead of
  scanning library folders.
- Keyboard shortcuts.
- Undo for accepted Incoming tracks.
- Moving the metadata providers behind a single Candidate-source interface (architecture review
  candidate #2).

## Further Notes

- Glossary terms used here (Incoming track, Candidate, Existing album, Accept, Reject) are
  defined in `GLOSSARY.md`.
- Slice 1 corresponds to architecture review candidate #1 ("one track tags module in core");
  it is a prerequisite for trusting slice 3's "already in library" warning and for the future
  tag editor.
- Module boundary rule applies: the core tags module must not import from the importer; the
  importer and later the tag editor depend on it.
- Navidrome PID rule (CLAUDE.md) applies to Accept: the PID verdict must be computed and
  surfaced before a file at an existing library path is overwritten.
