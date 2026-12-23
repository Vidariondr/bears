# 02: Listen to an Unverified download before Let through or Discard

**What's wanted:** a play button on each Unverified download under **Needs you**, so the user can
hear which file is the right song before choosing **Let through** or **Discard**. Today a row
shows only the file name, quality, peer and what AcoustID heard (`UnverifiedRow` in
`frontend/src/modules/downloader/NeedsYouCard.tsx`), with nothing to listen to.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

## Found at /manual-test

Commit tested: `3639883` (branch `downloader`). Noted on the case "Downloader: a YouTube pick with
a pasted link" (result: pass), about the Unverified downloads seen in the Soulseek cases:

> as a side note. The needs you tracks downloaded from slskd need a preview button. I don't know
> which one is correct without listening to them.

Material to reuse: the importer already streams an Incoming track for preview
(`GET /api/importer/pending/{pending_id}/audio` in `backend/bears/modules/importer/router.py`,
a `FileResponse` with Range support); the downloader would need its own endpoint for a file in the
downloads folder (module boundary: no importer import). The smoke check fails on a second audio
player, so the play button has to use the app's one player, as Discovery's previews do.

Open questions for triage: play the whole file or from a point in it; also a play button on the
YouTube options (they link to the video today)?
