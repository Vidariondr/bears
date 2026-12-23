# 07: YouTube options alongside Unverified downloads, plus YouTube settings

**What to build:** a request that collected Unverified downloads on Soulseek and then reached
YouTube shows both together, so one decision ends it. Settings gains the number of YouTube
options and a cookies file. Spec: `.scratch/downloader/spec.md` ("YouTube", "Verification").

**Blocked by:** 05, 06

**Status:** resolved (implemented 2026-12-22; manual check pending)

- [x] A Needs you card lists the request's Unverified downloads first, then its YouTube options
      and the paste box. Let through or Pick ends the request; the other leftovers are deleted.
- [x] Discarding every Unverified download of a request that's waiting for a pick leaves it
      waiting for a pick (it doesn't fail).
- [x] Settings: number of YouTube options (default 5, 1–10).
- [x] Settings: upload a YouTube cookies file (stored in the app's state folder, passed to
      yt-dlp), see whether one is set, remove it.
- [x] Tests at the seam: Let through ends a waiting request and deletes the rest; Pick does the
      same; discard-all keeps it waiting; the options-count setting; cookies upload, use (the fake
      port receives it), and removal.
- [x] `docs/manual-test-cases.md`: a YouTube pick with a pasted link, and a request with an
      Unverified download next to its YouTube options.
- [x] CLAUDE.md "Current state": the downloader is built.

## Comments

- 2026-12-22 (implementer): built. The combined card, Let through / Pick / discard-all were
  already right after 05 + 06; 07 added their tests. New: the `youtube_option_count` setting, the
  cookies file (`<state>/youtube-cookies.txt`, mode 600, checked to be a Netscape cookies file of
  at most 1 MB; `PUT`/`DELETE /api/downloader/settings/youtube-cookies`, 422 when refused;
  `youtube_cookies: bool` in the settings), passed to both port operations. yt-dlp gets a private
  copy per call, since it writes its cookie jar back to the file in place. A YouTube attempt shows
  its video title (or the pasted link) instead of `watch?v=<id>`.
