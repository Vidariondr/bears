# 06: YouTube: Waiting for a pick

**What to build:** when a request reaches YouTube in the user's source order, it waits for the
user to Pick one of a few YouTube options (each linking to the video) or paste a link; the
picked audio goes straight to the importer. Library and Discovery rows show Waiting for a pick.
Spec: `.scratch/downloader/spec.md` ("YouTube", "Source order and running out"); glossary:
YouTube option, Waiting for a pick, Pick.

**Blocked by:** 02

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] Settings: source order, a list of Soulseek and YouTube (default Soulseek then YouTube;
      either may be left out, not both). A request moves to the next source only when the
      current one runs out; with no next source it ends as before.
- [x] A YouTube port: search (query, count) → options (id, title, channel, duration, thumbnail
      URL, url, from YouTube Music or not), and fetch (url, folder) → file. The real one wraps
      yt-dlp as a Python library, off the event loop; it's exercised only under
      `pytest -m live`. yt-dlp becomes a dependency.
- [x] Reaching YouTube: search YouTube Music first, top up from plain YouTube to 5 options without
      duplicates (query cleaned as for Soulseek), store them, and set the request to waiting for a
      pick. It holds no download slot.
- [x] The core Download request gains a "waiting for a pick" status (open, shown); the downloader
      sets and clears it through a new core function. Library and Discovery rows show "Waiting
      for a pick" through the shared download-state labels, linking to the Downloader page.
- [x] Needs you: each YouTube option with thumbnail, title (a link opening the video), channel,
      length and how far it is from the track's length, and Pick; a paste box taking any
      `youtube.com` / `youtu.be` / `music.youtube.com` video URL (anything else refused with a
      message). Cancel.
- [x] Pick takes a slot, fetches the best audio-only stream without transcoding (`.opus`/`.m4a`),
      skips Verification, moves the file to the import folder and calls `record_arrival`. A
      failed fetch puts the request back to waiting with the error shown.
- [x] Tests at the seam with a fake port: source order both ways and with one source left out;
      options stored and not searched again per page load; pick; pasted link; bad link; fetch
      failure; waiting doesn't hold a slot; the core status as rows read it. Vitest for the
      length-difference text.

## Comments

- Core status value: `waiting` (`download_requests.WAITING`, in OPEN and SHOWN), set with
  `record_waiting` and cleared with `record_resumed`; `record_arrival`, `record_failure` and
  `cancel_request` also move from it.
- yt-dlp facts (live, 2026.12.12): YouTube Music's flat search entries carry only id and title,
  so the music search reads each video in full (~3 s a video, ~14 s for 5); plain YouTube stays
  flat. A music song's channel shown is its `artists`. Fetch `bestaudio` + `FFmpegVideoRemuxer
  webm>opus` gave a `.opus` for the test video, also inside the image as uid 1000 (deno 2.5.6
  from `denoland/deno:bin-2.5.6`).
- `scripts/manual-env check`: the stack came up (bears, navidrome, slskd running, no restarts);
  its live-test step failed only on `musicbrainz/search_recordings` (`releases.0.date` missing
  in today's MusicBrainz reply), unrelated to this ticket. The new YouTube live tests passed there.
- YouTube never runs out, so with "YouTube, then Soulseek" Soulseek is never reached;
  the order still exists as the spec asks.
- Review fix (2026-12-22): Cancel now stops a running YouTube download (the port takes a stop
  signal; yt-dlp is stopped from a progress hook) and removes what arrived, instead of letting
  it finish and deleting the file afterwards. Two quick Picks: only the first gets through, the
  second gets 409 "This download isn't waiting for a pick."
