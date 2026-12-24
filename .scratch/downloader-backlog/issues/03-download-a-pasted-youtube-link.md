# 03: Download a pasted YouTube link from the Downloader page

**What's wanted:** a box on the **Downloader** page where the user pastes a YouTube link and
Bears downloads it into the import folder, without first making a Download request from the
Library or Discovery. Today a link can only be pasted inside a request's **Needs you** card
("None of these? Paste a YouTube link", `PasteLink` in
`frontend/src/modules/downloader/NeedsYouCard.tsx:180`), which exists only after a request's
YouTube search came back for the user to pick.

Material to reuse:

- `video_url(text)` (`backend/bears/modules/downloader/youtube.py:37`) already recognises a
  watch page, a short, an embed, `youtu.be/<id>` and `music.youtube.com/watch?v=<id>`, and the
  pick path refuses anything else with "That isn't a link to a YouTube video."
  (`youtube.py:178`).
- `pick(row_id, url=...)` (`youtube.py:163`) downloads a link for an existing downloader row; the
  rows and their `Target` (`backend/bears/modules/downloader/store.py:35`) all come from a core
  Download request (`bears.core.library.download_requests`), with an artist and title.

**To settle at triage:**

- What a pasted link becomes: a downloader row with no Download request behind it (so `Target`
  needs an optional request and a title taken from the video), or a core Download request made
  from the video's own title and channel.
- Whether it shows under **Active** / **Finished** like a request, with **What was tried**
  showing the link.
- Playlists: a link with `&list=` downloads the one video, or is refused.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

Asked for by the user on 2026-12-24, after the Audio editor's `/manual-test`: "add a youtube
link input box to the downloader".
