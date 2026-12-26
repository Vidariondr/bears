# 04: A pasted link's request shows only after a reload

**What's wrong:** after pasting a YouTube video or playlist link on the Downloader page, nothing
shows under **Active** (or anywhere) until the page is reloaded. The paste returns before the
downloader has a row for the request, the page's one refresh after it finds nothing running,
and with nothing active the page doesn't poll (`frontend/src/modules/downloader/index.tsx:51`:
`const polling = sections !== null && anythingActive(sections)`), so it never looks again.

Cause, as far as it shows: `paste` (`backend/bears/modules/downloader/pasted.py:116`) makes the
request with `download_requests.request_pasted` (`bears/core/library/download_requests.py:226`),
which writes the core Download request and queues its job; the Downloader page lists the
downloader's own rows (`GET /api/downloader/requests`), which appear only once the worker picks
the job up, about 3 s later.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

## Found at /manual-test

Commit tested: `6927003` (branch `backlog-run`). Cases "Downloader: paste a YouTube video link"
and "Downloader: paste a YouTube playlist link" (issue downloader-backlog 03):

> Expected: [...] then a request "Take on Me" by a-ha tagged **Pasted link** shows under
> **Active** ("Downloading"; Soulseek is never searched) and ends under **Finished** as "Sent to
> the importer".

Result: fails (video), pass (playlist). The user's notes:

> it never shows in active. They do after refresh

> same as above

Reproduced through the API on the same env, nothing else running:

```
$ curl -s -X POST localhost:8100/api/downloader/paste -H 'content-type: application/json' -d '{"url":"https://youtu.be/s6VaeFCxta8"}'
{"made":1,"confirm":null}
# then GET /api/downloader/requests once a second:
"needs_you":[ "active":[ "queued":[
"needs_you":[ "active":[ "queued":[
"needs_you":[ "active":[ "queued":[
"needs_you":[ "active":[{"id":18,"artist":"a-ha","title":"Hunting High and Low (Official Video)",...
```

Regression case: "Downloader: a pasted link shows without a reload".
