# 06: YouTube: Waiting for a pick

**What to build:** when a request reaches YouTube in the user's source order, it waits for the
user to Pick one of a few YouTube options (each linking to the video) or paste a link; the
picked audio goes straight to the importer. Library and Discovery rows show Waiting for a pick.
Spec: `.scratch/downloader/spec.md` ("YouTube", "Source order and running out"); glossary:
YouTube option, Waiting for a pick, Pick.

**Blocked by:** 02

**Status:** ready-for-agent

- [ ] Settings: source order, a list of Soulseek and YouTube (default Soulseek then YouTube;
      either may be left out, not both). A request moves to the next source only when the
      current one runs out; with no next source it ends as before.
- [ ] A YouTube port: search (query, count) → options (id, title, channel, duration, thumbnail
      URL, url, from YouTube Music or not), and fetch (url, folder) → file. The real one wraps
      yt-dlp as a Python library, off the event loop; it's exercised only under
      `pytest -m live`. yt-dlp becomes a dependency.
- [ ] Reaching YouTube: search YouTube Music first, top up from plain YouTube to 5 options without
      duplicates (query cleaned as for Soulseek), store them, and set the request to waiting for a
      pick. It holds no download slot.
- [ ] The core Download request gains a "waiting for a pick" status (open, shown); the downloader
      sets and clears it through a new core function. Library and Discovery rows show "Waiting
      for a pick" through the shared download-state labels, linking to the Downloader page.
- [ ] Needs you: each YouTube option with thumbnail, title (a link opening the video), channel,
      length and how far it is from the track's length, and Pick; a paste box taking any
      `youtube.com` / `youtu.be` / `music.youtube.com` video URL (anything else refused with a
      message). Cancel.
- [ ] Pick takes a slot, fetches the best audio-only stream without transcoding (`.opus`/`.m4a`),
      skips Verification, moves the file to the import folder and calls `record_arrival`. A
      failed fetch puts the request back to waiting with the error shown.
- [ ] Tests at the seam with a fake port: source order both ways and with one source left out;
      options stored and not searched again per page load; pick; pasted link; bad link; fetch
      failure; waiting doesn't hold a slot; the core status as rows read it. Vitest for the
      length-difference text.
