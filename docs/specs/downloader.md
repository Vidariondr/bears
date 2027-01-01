# Spec: Downloader — Soulseek and YouTube

Status: resolved (implemented 2026-12-22; manual check pending)

## Problem Statement

The Library (Redownload, Find download for a Missing track) and Discovery (picked Playlist
tracks) already create **Download requests**, but the downloader is a stub, so nothing fulfils
them: the Library hides its download buttons and Discovery offers no downloads. The user has to
find, download and copy every file into the import folder by hand.

Two sources matter to the user. Soulseek (through the sibling slskd container) has good-quality
files and can be trusted to run unattended. YouTube has almost everything, but it's hard to pick
the right upload automatically (music videos with intros, live versions, lyric videos), so a
person must choose. Either source can hand back the wrong song, so a file should be checked by
its audio before the importer sees it. That check (AcoustID) makes mistakes and doesn't know
every recording, so the user must be able to overrule it.

## Solution

The downloader fulfils every Download request, unattended where it can and asking the user only
when it has to (GLOSSARY.md, "Downloading"):

- Each request tries the **Download sources** in the user's order (default Soulseek, then
  YouTube), moving to the next source only when the current one runs out.
- **Soulseek** is fully automatic: Bears searches, picks the best file within the user's quality
  range, downloads it, and moves to the next result when a transfer fails, stalls, or the file
  isn't confirmed.
- Every Soulseek file goes through **Verification** (AcoustID) before it reaches the import
  folder. A file Verification doesn't confirm becomes an **Unverified download** that the user
  can **Let through** or **Discard**.
- When a request reaches **YouTube** it is **Waiting for a pick**: the user sees a few **YouTube
  options**, each linking to the video, and a box to paste a link of their own, and **Picks** one.
  A picked file skips Verification and goes straight to the importer.
- Files are downloaded into a private downloads folder; only confirmed, let-through or picked
  files move into the import folder, where the importer reviews them as before.
- The Downloader page (today a placeholder) shows what needs the user, what's running, what's
  queued, and what finished in the last 7 days. A Downloader section in Settings holds the source
  order, quality range, YouTube options, cookies file, how many downloads run at once and how
  long a stuck transfer waits.

Layout: variant A ("Sections") of the prototype on branch `prototype/downloader-page` (commit
`1a299e0`, `frontend/src/modules/downloader/prototype/VariantA.tsx`, with `bits.tsx` and
`mockData.ts`). The user picked it over B (list + detail) and C (decision deck + log table) on
2026-12-22. Fold it in by rewriting it, not by copying the prototype code.

## User Stories

### Requesting and following downloads

1. As a user, I want every Download request from the Library and Discovery to be fulfilled
   without further action, so that asking for a track is enough to get it.
2. As a user, I want the Library's Redownload and Find download buttons and Discovery's Download
   bar to appear now that a downloader exists, so that I can request tracks.
3. As a user, I want a Downloader page in the nav, so that I can see every download in one place.
4. As a user, I want the Downloader nav entry to show how many downloads need me, so that I
   notice when I have to choose something.
5. As a user, I want the Downloader page's top section, Needs you, to list every request waiting
   for a pick and every request with Unverified downloads, so that all my decisions are together.
6. As a user, I want an Active section with each running request's state (searching, in a peer's
   queue, downloading with progress and speed), the peer and the file's quality, so that I can
   see what's happening.
7. As a user, I want a Queued section listing requests waiting for a free download slot, so that
   I know they haven't been forgotten.
8. As a user, I want a Finished section with what ended in the last 7 days (sent to the importer,
   failed with its reason, or cancelled), so that I can see what came of my requests.
9. As a user, I want to see where each request came from (Redownload, Missing track, Discovery),
   so that I recognise why it's there.
10. As a user, I want to Cancel a queued, running or waiting request from the Downloader page, so
    that I can drop something I no longer want.
11. As a user, I want a failed request to offer Try again, on the Downloader page and on its
    Library or Discovery row, so that I can retry later without requesting it from scratch.
12. As a user, I want Try again to start over from the first Download source but skip the
    Soulseek files already tried, so that it doesn't download the same wrong file again.
13. As a user, I want to see, per request, what was tried (source, peer, file, quality, and why
    it was dropped), so that I understand why a request ended up needing me or failing.
14. As a user, I want Library and Discovery rows to show "Waiting for a pick" with a link to the
    Downloader page, so that I know a track needs me without opening the Downloader page.
15. As a user, I want cancelling a request elsewhere (the Library track removed, the Missing track
    filled by another Accept) to stop its download, so that Bears doesn't fetch unwanted files.

### Soulseek

16. As a user, I want Soulseek downloads to happen automatically, so that most tracks arrive
    without my attention.
17. As a user, I want Bears to search Soulseek by artist and title with "feat." credits and
    bracketed suffixes removed, so that the search finds files named in the usual ways.
18. As a user, I want only files whose name contains the title's words and whose length is within
    10 seconds of the track's to count, so that other songs aren't downloaded.
19. As a user, I want files labelled live, remix, instrumental, acoustic, karaoke, cover or edit to
    be ruled out unless the requested title says the same, so that I don't get the wrong version.
20. As a user, I want Bears to search once more by title alone when the first search finds
    nothing usable, so that oddly named files are still found.
21. As a user, I want to set a quality floor and ceiling for Soulseek, so that I get neither 128
    kbps files nor huge hi-res files.
22. As a user, I want files outside my quality range ignored entirely, so that the request moves
    on instead of settling for something I don't want.
23. As a user, I want the highest quality in my range preferred, and among equal quality a free
    upload slot, then a faster peer, then a length closer to the track's, so that downloads are
    good and quick.
24. As a user, I want tracks of the same album to prefer the peer and folder already used for
    another track of that album, so that an album's tracks come from one rip.
25. As a user, I want a failed transfer, an offline peer, or a transfer stuck or queued too long
    to move on to the next Soulseek result automatically, so that one bad peer doesn't stall a
    request. (#46) A peer that doesn't answer or turns the file down at once costs no try, and
    one that didn't answer in time is asked once more at the end: see "Transfers and retries".
26. As a user, I want to set how long a stuck or queued transfer waits before it's abandoned
    (default 10 minutes), so that I can be patient or impatient as I like.
27. As a user, I want Bears to give up on Soulseek after about 5 tries for a request and move to
    the next source, so that a hopeless search doesn't go on forever. (#46) Only a Soulseek try
    counts toward the 5; every file asked counts toward a second limit of 20.
28. As a user, I want to see in Settings whether Bears can reach slskd, so that I can tell a
    broken connection from a track nobody shares. (#51) slskd trouble (slskd can't be reached,
    doesn't answer in time, or isn't logged in to Soulseek) is waited out briefly and never
    counted against a peer: see "Source order and running out".

### Verification

29. As a user, I want every Soulseek file checked by its audio before it reaches the importer, so
    that wrong songs don't pile up in my import queue.
30. As a user, I want a file to count as confirmed when AcoustID recognises the requested
    recording, or the same artist and title, so that the album version and the single version of
    a song both pass.
31. As a user, I want a file AcoustID says is another song, or doesn't know, to wait for me as an
    Unverified download instead of being thrown away, so that AcoustID's mistakes don't cost me
    a good file.
32. As a user, I want each Unverified download to show its file name, quality, peer, and what
    AcoustID heard (or that it didn't know the recording), so that I can judge it.
33. As a user, I want an Unverified download to appear under Needs you as soon as it's
    downloaded, while Soulseek keeps trying other files, so that I can end the request early.
34. As a user, I want Let through to send an Unverified download to the importer and end the
    request (stopping any remaining tries), so that one decision finishes it.
35. As a user, I want Discard to delete an Unverified download at once, so that bad files don't
    take up space.
36. As a user, I want leftover Unverified downloads deleted when a request ends some other way, so
    that nothing lingers in the downloads folder.
37. As a user, I want downloads to go straight to the importer when no AcoustID key is set, with a
    warning in Settings that Verification is off, so that the downloader still works without
    a key.

### YouTube

38. As a user, I want a request to become Waiting for a pick when it reaches YouTube, so that I
    choose the upload instead of Bears guessing.
39. As a user, I want Bears to search YouTube Music first and plain YouTube second, so that
    official audio uploads come before music videos.
40. As a user, I want a few YouTube options per request (5 by default, set in Settings), each with
    title, channel, length, how far that is from the track's length, and a thumbnail, so that I
    can spot the right one.
41. As a user, I want each YouTube option to link to the video on YouTube, so that I can listen
    before picking.
42. As a user, I want a box to paste a YouTube link of my own, so that I can get the track when
    none of the options is right.
43. As a user, I want the Unverified downloads a request collected on Soulseek shown next to its
    YouTube options, so that I make one decision with everything in front of me.
44. As a user, I want a picked YouTube download to skip Verification and go straight to the
    importer, so that my own choice isn't second-guessed.
45. As a user, I want YouTube audio kept in its original format and never converted, so that
    files don't pretend to be better than they are.
46. As a user, I want to upload a YouTube cookies file in Settings, so that age-restricted videos
    and YouTube's bot checks don't block downloads.
47. As a user, I want requests waiting for a pick not to take up a download slot, so that other
    downloads keep going while I'm away.

### Settings

48. As a user, I want to set the order of the Download sources (default Soulseek then YouTube),
    so that I decide which source is tried first.
49. As a user, I want to set how many downloads run at once (default 3), so that I can match it to
    my connection.
50. As a user, I want my Downloader settings kept across restarts, so that I set them once.

### Operations

51. As a self-hoster, I want downloads to land in a downloads folder the importer doesn't watch,
    so that the importer only sees files that are ready.
52. As a self-hoster, I want the compose file and README to include that folder and the slskd URL
    and API key, so that the stack works on first start.
53. As a self-hoster, I want downloads interrupted by a restart to pick up again, so that a restart
    doesn't lose requests.
54. As a self-hoster, I want the downloader to be switched off by its module flag like every other
    module, so that I can run Bears without it.

## Implementation Decisions

### Ownership and the module boundary

- The downloader module owns its own tables and logic and imports only from `bears.core`. The
  handoff to the importer stays a file appearing in the import folder; the handoff from the
  Library and Discovery stays the `download.request` job and the core Download request.
- The core Download request gains one status, **waiting for a pick**, which counts as on its way
  (open) and as a state a row shows. The downloader sets it and clears it through a new core
  function alongside `record_arrival` / `record_failure`. Everything finer (searching,
  downloading, Unverified downloads) stays inside the downloader and is shown only on its page.
- Try again from a Library or Discovery row re-requests the track the way a failed request is
  re-requested today (a new Download request). The downloader carries the set of Soulseek files
  already tried for the same target over to the new request, so they're skipped.

### Running downloads (the supervisor)

- The job queue runs one job at a time per lane, which can't give N downloads at once. So the
  `download.request` handler only *admits* the request: it stores a downloader row and returns.
  A downloader supervisor (an asyncio loop started with the app) runs up to N admitted requests
  at once, N being the "downloads at once" setting, read each time a slot frees.
- Requests waiting for a pick don't hold a slot. A pick takes a slot again for the YouTube
  download.
- The downloader's state per request lives in its tables, so after a restart the supervisor picks
  up every request that wasn't finished, starting its current step again (handlers must be safe
  to repeat, as the job queue already requires).
- Cancellation: the supervisor checks the core request's cancelled state (`is_cancelled`) between
  steps and on each progress poll, and stops the slskd transfer or yt-dlp download.

### Downloader data

A downloader request row per Download request, holding: the request's search text (artist, title,
album, duration, recording MBID), its state, the index of its current source, the current attempt
(peer, file, quality, progress, when it last progressed), its YouTube options while Waiting for a
pick, and timestamps. One row per attempt (source, peer, file, quality, outcome text) for "what
was tried". One row per Unverified download (path in the downloads folder, file name, quality,
peer, the reason — another recording or unknown — and what AcoustID heard). Finished rows older
than 7 days are not shown; deleting them is left to the implementer.

States, from the prototype (`mockData.ts`), trimmed:

```ts
type State =
  | 'queued'            // admitted, waiting for a slot
  | 'searching'         // Soulseek search running
  | 'queued-remote'     // in the peer's upload queue
  | 'downloading'       // transfer running, with progress
  | 'verifying'         // AcoustID check
  | 'waiting-for-pick'  // reached YouTube, no slot held
  | 'sent'              // file moved into the import folder (record_arrival)
  | 'failed'            // every source ran out, nothing to decide
  | 'cancelled'
// "Needs you" = waiting-for-pick, or any state with Unverified downloads left
```

### Source order and running out

- The source order is one global setting, a list of `soulseek` and `youtube`; default
  `[soulseek, youtube]`. Either may be left out.
- Soulseek runs out for a request (#46) after **5 Soulseek tries**, after **20 files asked**
  (every ask counts, a try or not), or when no qualifying file is left, whichever comes first.
  Both are counted from the request's recorded attempts (each says whether it was a try), so a
  restart keeps them. Try again is a new request: both start from 0, and every file tried by an
  earlier request for the target is still skipped. The slow failures are bounded by 5 × the
  stuck timeout, the free asks by 20 × slskd's enqueue wait (about 5 s each). YouTube never runs
  out on its own: it waits for the user.
- The ran-out message counts the tries: "None of 3 Soulseek downloads worked out; the last,
  from X: … (and 9 other files asked for)." With no tries, only asks: "None of the 12 files
  asked for on Soulseek came through; the last, X: didn't answer in time." A file asked for
  twice counts once. With one file asked (or no file), the message is as before.
- slskd trouble (#51) is waited out, wherever it shows up in the Soulseek step: searching
  (slskd refuses or fails the search, answers none of the status polls, fails the responses
  fetch twice, or finds nothing while not logged in), asking a peer for a file (turned down
  while slskd's server state says it isn't logged in or can't be reached), or following a
  transfer. Bears checks slskd's server state (`GET /api/v0/server`, as the Settings check does)
  every 5 s for up to about 60 s per stretch of trouble. The request keeps its state meanwhile.
  - slskd back: the step carries on where it was (the same text searched again, the same file
    asked for again, the same transfer followed). Nothing is counted against the peer or the
    attempt limit, the stuck timeout doesn't run during the wait, and the wait isn't in "What
    was tried". A file turned down the same way again right after slskd came back is the
    peer's failure, as any other turn-down, so it can't loop.
  - slskd still in trouble: Soulseek is out of reach ("Couldn't reach Soulseek (see
    Settings).") and the request moves on to the next source. A transfer being followed is
    cancelled in slskd, and its attempt is dropped: it isn't a try.
  - A status poll that times out only means "not done yet", and the responses fetch (about 250
    peers' file lists) gets the slow timeout and a second go after a timeout.
- If every source runs out and the request has no Unverified downloads, it's failed
  (`record_failure` with a reason the user reads, e.g. "Nothing found on Soulseek, and YouTube is
  turned off"). If it has Unverified downloads and no YouTube, it stays under Needs you until the
  user Lets one through or Discards them all (then it's failed).

### Soulseek search and choice

- Talk to slskd through its REST API via `bears.core.http` (a new per-service entry: timeout,
  base URL and API key from env `BEARS_SLSKD_URL` / `BEARS_SLSKD_API_KEY`). The issue that
  builds this checks the real API (search, search responses, enqueue transfer, transfer state,
  cancel) against a running slskd and quotes the responses, as `docs/agents/issue-tracker.md`
  requires.
- Search text: `artist title`, with "feat."/"ft."/"featuring" credits and bracketed or dashed
  suffixes removed. If nothing qualifies, one more search with the title alone.
- A file qualifies when:
  - its name (without folder and extension) contains every word of the cleaned title,
    ignoring case and accents;
  - its length, when slskd reports one, is within ±10 s of the request's duration (no duration
    on either side: length isn't checked);
  - it isn't labelled with a near-miss word — live, remix, instrumental, acoustic, karaoke,
    cover, edit — that the requested title doesn't contain;
  - its quality is within the floor and ceiling;
  - it wasn't already tried for this request (or the request it was retried from).
- The brief for this lists near-misses that must not match (e.g. "Hey (Live)" for "Hey"; "Vol. 1"
  vs "Vol. 2"; "Song" vs "Song Two") next to the cases that must, and runs the rule against real
  slskd results for a few `test_music/` tracks.
- Quality scale (best first): FLAC 24-bit, FLAC 16-bit, other lossless (ALAC/WAV), MP3 320, MP3
  V0, AAC/Opus/Vorbis ≥ 256 kbps, MP3 256, MP3 V2 / ≥ 192 kbps, MP3 128 / anything lower. The
  floor and ceiling are two points on this scale. Defaults: ceiling FLAC 16-bit, floor MP3 V0.
  A file's quality comes from slskd's search response (extension, bit rate, bit depth, VBR flag);
  a file whose quality can't be told is placed by extension at the lowest rung of its kind.
- Ranking among qualifying files: higher quality; then same peer and folder as an earlier
  request of the same album (same album key, or same artist + album text for Discovery); then a
  free upload slot; then upload speed; then length closer to the duration.

### Transfers and retries

- Move to the next qualifying file when: the transfer fails or is rejected; the peer is offline;
  no progress (bytes) for the stuck timeout, whether queued remotely or mid-transfer (setting,
  default 10 min); or Verification doesn't confirm the file. slskd trouble isn't one of these:
  it's waited out ("Source order and running out").
- Which of those are Soulseek tries (#46), with what "What was tried" says:

  | Outcome of an ask | A try | "What was tried" |
  |---|---|---|
  | 404 (slskd: the peer appears to be offline) | no | `<peer> isn't online` |
  | 500 "The wait timed out after … milliseconds" | no | `<peer> didn't answer in time` |
  | any other 5xx | no | `<peer> couldn't be reached` |
  | any other 4xx | no | `<peer> isn't online` |
  | 200/201 with no transfer, or already downloading for another attempt | no | as before |
  | rejected by the peer; the transfer broke off, errored, timed out, went missing or was cancelled outside Bears | no | as before |
  | stuck, or waiting in the peer's queue, for the stuck timeout | **yes** | as before |
  | finished, but Verification didn't confirm it (an Unverified download) | **yes** | as before |
  | slskd finished it, but it isn't in the attempt's folder | **yes** | as before |

- A peer that didn't answer in time (the 500 timeout) is held back, not dropped: once every
  untried file has been asked, each held-back file is asked **once more**, in the order first
  asked (the ranking's), and that ask counts toward the 20. A file from an offline peer isn't
  asked again in that request. Otherwise a file is never asked twice for a target, within a
  request or across them (Try again).
- slskd writes into its own downloads folder, now the downloader's private downloads folder (not
  the import folder). A finished transfer's file is found by the path slskd reports.

### Verification

- Fingerprint the finished file with fpcalc (injectable, as the importer's AcoustID source does
  it) and look it up through the core AcoustID client.
- Confirmed when any returned recording either has the request's recording MBID, or matches the
  request's artist and title by `same_track`. (The user's "Without You" has different MBIDs in
  the file and in ListenBrainz, so MBID alone isn't enough.)
- Otherwise: "another recording" when AcoustID returned recordings (keep the best one's artist –
  title to show), "unknown" when it returned none. Either way the file becomes an Unverified
  download and the request moves on to its next attempt.
- No AcoustID key: no Verification; every Soulseek file is sent.
- A confirmed file, a let-through file and a picked YouTube file are moved into the import folder
  (atomically, keeping the file name, de-duplicated if the name is taken) and reported with
  `record_arrival`. That ends the request; its leftover Unverified downloads are deleted.

### YouTube

- A YouTube port with two operations: search (query, count) → options (id, title, channel,
  duration, thumbnail URL, url, from YouTube Music or not); fetch (url, folder) → file path. The
  real one wraps yt-dlp as a Python library, run off the event loop. Tests swap the port.
- Search YouTube Music first; if it gives fewer options than the setting, top up from plain
  YouTube, without duplicates. Query: `artist title`, cleaned as for Soulseek.
- The options are stored when the request reaches YouTube, so the page doesn't search again on
  each load.
- Fetch the best audio-only stream and keep it as it comes (Opus or AAC remuxed into
  `.opus`/`.m4a`); never transcode. A pasted link is any `youtube.com` / `youtu.be` /
  `music.youtube.com` video URL; anything else is refused with a message.
- The cookies file, when uploaded, is stored in the app's state folder and passed to yt-dlp. The
  Settings page shows whether one is set, and lets the user remove it.
- A YouTube fetch that fails puts the request back to Waiting for a pick with the error shown.

### Downloader API (prefix `/api/downloader`)

- A list endpoint returning the page's sections (needs you, active, queued, finished in the last
  7 days), each request with its track text, origin, state, current attempt and progress, attempts,
  Unverified downloads, and YouTube options. The page polls it while anything is active.
- A count endpoint (or field) for the nav badge: requests that need the user.
- Actions per request: pick (an option id or a pasted URL), let through (an Unverified download),
  discard (an Unverified download), cancel, try again.
- Settings endpoints for the Downloader section, plus slskd status (reachable or not, logged in
  to Soulseek or not) and whether Verification is on (an AcoustID key is set).
- Messages the user reads follow `CODING_STANDARDS.md` "User-facing copy": internal terms only
  where their glossary entry is a UI label (Pick, Let through, Discard, Waiting for a pick are).

### Settings

Stored through the core settings store: source order, quality floor, quality ceiling, number of
YouTube options (default 5, 1–10), downloads at once (default 3, 1–10), stuck timeout in minutes
(default 10, 1–120). slskd URL and API key stay in env vars, like Navidrome's.

### Frontend

- The Downloader page rewrites prototype variant A: Needs you (a card per request, Unverified
  downloads first, then the YouTube options with their links and Pick buttons, the paste box,
  "What was tried" collapsed, Cancel), Active (track, state, peer and quality, progress bar,
  speed, Cancel), Queued (Cancel), Finished in the last 7 days (outcome or failure reason, Try
  again on failed). Empty sections say so.
- A nav badge on Downloader with the needs-you count.
- Library and Discovery rows show Waiting for a pick through the shared download-state labels,
  linking to the Downloader page.
- A Downloader section on the Settings page.

### Deployment

- New `BEARS_DOWNLOADS_DIR` (default `/data/downloads`). Compose mounts the same host folder into
  Bears and as slskd's downloads folder; the import folder is no longer mounted into slskd. The
  README's production section adds the folder to the list to create.
- Compose passes `BEARS_SLSKD_URL` / `BEARS_SLSKD_API_KEY`, and configures slskd with the same API
  key. The issue checks how the slskd image takes an API key from the environment and quotes it.
- yt-dlp is added as a Python dependency. yt-dlp works best with ffmpeg (already in the image) for
  remuxing.

## Testing Decisions

- A good test drives the downloader the way the app does and checks what the user would see:
  create a Download request, let the job and the supervisor run, then assert on the Downloader
  API's sections, the file in the import folder, and the core Download request's state as the
  Library and Discovery read it. No test reaches into the supervisor's internals or private
  helpers.
- Seams (agreed with the user on 2026-12-22):
  1. **The downloader's HTTP API plus the `download.request` job**: the one seam for behaviour,
     the way the importer's and Discovery's `*_http.py` tests work.
  2. **slskd and AcoustID through `http_wire`**: the fake slskd answers searches from recorded
     responses (`tests/fixtures/http/slskd/`, recorded once from a real slskd with a README saying
     when), and "finishes" a transfer by writing a file into the test's downloads folder.
  3. **A YouTube port**, swapped for a fake in tests; the real yt-dlp only under
     `pytest -m live`.
  4. **Fingerprinting injected**, as the importer's AcoustID source does it; lookups through
     `http_wire`.
  5. **A clock**, so the stuck timeout is tested without waiting.
- Backend tests cover: the qualifying and ranking rules (near-misses included), retries on each
  failure kind, the 5-attempt limit, source order and running out, Verification's outcomes and
  the no-key path, Unverified downloads (shown at once, let through, discard, deleted when the
  request ends), Waiting for a pick (options stored, pick, pasted link, bad link, fetch failure),
  cancellation from the core, Try again skipping tried files, the concurrency limit and waiting
  requests not holding a slot, resuming after a restart, the settings and their limits, and the
  module flag.
- Prior art: `tests/modules/discovery/test_download_picks_http.py` and
  `tests/modules/library/test_download_requests_http.py` (requests from the other side, with a
  `downloader` fixture to replace with the real one), `tests/modules/importer/` (`*_http.py`,
  the injected AcoustID fingerprinting in `test_candidate_sources.py`),
  `tests/core/test_jobs.py`, and `tests/http_wire.py`.
- Frontend: Vitest for pure logic only (sorting requests into sections, the needs-you count,
  length-difference text), as `*.test.ts` beside it.
- The smoke check covers the Downloader page with slskd unreachable: no console errors.
- The maintainer tries the real stack by hand after the compose, Dockerfile and entrypoint
  changes, and tests by hand a Soulseek download end to end, an Unverified download let through,
  and a YouTube pick with a pasted link.

## Out of Scope

- Downloading whole albums or playlists as one job; a request stays one track. (Tracks of one
  album only prefer the same peer. A pasted YouTube playlist link makes one request per video:
  downloader-backlog 03.)
- Transcoding anything, including converting above-ceiling files down.
- Playing a YouTube option inside Bears (it links out instead).
- Sources other than Soulseek and YouTube (Bandcamp, Deezer, torrents).
- A per-request choice of source or quality.
- Detecting fake lossless files (upsampled MP3s labelled FLAC).
- Uploading files from the browser: importer issue 43.
- Deezer playlist / m3u bulk downloads and charts: later Discovery slices.

## Further Notes

- Grilled on 2026-12-22. The glossary's "Downloading" section holds the terms (Download source,
  Verification, Unverified download, Let through, Discard, YouTube option, Waiting for a pick,
  Pick).
- `docker-compose.yml` today mounts slskd's downloads folder onto the import folder; that is the
  first thing this spec changes, since Verification must happen before the importer sees a file.
- Importer issue 41 (warn when the cover isn't square) becomes more likely to fire: YouTube
  downloads often embed a 16:9 thumbnail.
- Importer issue 40 (a Discovery request ranks its recording first) matters more once Discovery
  requests are actually fulfilled.
