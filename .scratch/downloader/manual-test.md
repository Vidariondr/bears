# Manual test saved for later: the downloader, tickets 02 and 07

Run on `3639883` (branch `downloader`) on 2026-12-23; every other targeted case passed, and
downloader-backlog 01 and 02 were filed from the notes. Not run yet:

- the two cases below (the Discovery download was blocked by the network the user was on; the
  cookies file was left for later);
- "Downloader: an Unverified download next to its YouTube options", which is in
  `docs/manual-test-cases.md` and comes with `scripts/manual-env cases`;
- the regression list (`scripts/manual-env cases`).

Soulseek needs the slskd started by hand behind the VPN (container `bears-manual-slskd`, see
`docker-compose.manual.yml`).

## Downloader: a Discovery download

In **Settings**, set **ListenBrainz username** to `LB_USER`, **Save**, and open
**Discovery**. Open a Weekly Jams Playlist, tick one track that isn't In Library, and press the
bar's **Download 1 track**; then open **Downloader**. Afterwards empty the username and **Save**
(set back). Issue downloader 02.

Expected: the request shows with a DISCOVERY tag (not MISSING TRACK), goes through Searching
Soulseek and downloading, and ends as "Sent to the importer" (or under **Needs you** if it
wasn't confirmed, or waiting for a YouTube pick if Soulseek had nothing: note which). The
Playlist's row says "Waiting in import" once it's sent.

Result: (pass / fail / feels wrong)
Notes:

## Downloader settings: the YouTube cookies file

In **Settings** → Downloader → **YouTube cookies** (issue downloader 07):
1. Make a file that isn't a cookies file: `! printf 'hello\n' > /tmp/not-cookies.txt`. Press
   **Upload…** and choose `/tmp/not-cookies.txt`.
2. Make a cookies file:
   `! printf '# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t2000000000\tPREF\tf6=40000000\n' > /tmp/cookies.txt`.
   Press **Upload…** and choose `/tmp/cookies.txt`.
3. Press **Remove**.

Expected: 1. In red, "That isn't a cookies file. Export your youtube.com cookies in the Netscape
format (cookies.txt) and upload that.", and it still says "No cookies file.". 2. "A cookies file
is set.", with **Replace…** and **Remove**. 3. "No cookies file." and **Upload…** again.

Result: (pass / fail / feels wrong)
Notes:
