# 07: YouTube options alongside Unverified downloads, plus YouTube settings

**What to build:** a request that collected Unverified downloads on Soulseek and then reached
YouTube shows both together, so one decision ends it. Settings gains the number of YouTube
options and a cookies file. Spec: `.scratch/downloader/spec.md` ("YouTube", "Verification").

**Blocked by:** 05, 06

**Status:** ready-for-agent

- [ ] A Needs you card lists the request's Unverified downloads first, then its YouTube options
      and the paste box. Let through or Pick ends the request; the other leftovers are deleted.
- [ ] Discarding every Unverified download of a request that's waiting for a pick leaves it
      waiting for a pick (it doesn't fail).
- [ ] Settings: number of YouTube options (default 5, 1–10).
- [ ] Settings: upload a YouTube cookies file (stored in the app's state folder, passed to
      yt-dlp), see whether one is set, remove it.
- [ ] Tests at the seam: Let through ends a waiting request and deletes the rest; Pick does the
      same; discard-all keeps it waiting; the options-count setting; cookies upload, use (the fake
      port receives it), and removal.
- [ ] `docs/manual-test-cases.md`: a YouTube pick with a pasted link, and a request with an
      Unverified download next to its YouTube options.
- [ ] CLAUDE.md "Current state": the downloader is built.
