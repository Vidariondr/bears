# 01: A failed request stays under Finished, with Try again, after it was tried again

**What's wrong:** pressing **Try again** on a failed request makes a new request, which shows
under **Active**, but the failed one stays under **Finished in the last 7 days** as it was, with
its **Try again** button still there. The user expects it to leave the list once it's been tried
again ("moved to active").

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

## Found at /manual-test

Commit tested: `3639883` (branch `downloader`). Case "Downloader: Soulseek out of reach, then
Try again", step 4:

> Start it again: `! docker start bears-manual-slskd`; reload **Settings** until it says
> "Connected to Soulseek." (a few seconds). On **Downloader**, press **Try again** on the failed
> request.

> Expected: [...] 4. A new request appears under **Active**, searches and downloads, opens **What
> was tried** with what it tried, and ends as "Sent to the importer"

Result: pass. The user's note:

> when try again is clicked, the row should disappear. Moved to active.

Evidence: after the run, `GET /api/downloader/requests` lists both under `finished`, the retry
sent and the original still failed:

```
"id":5, "title":"I’ll Be Waiting", "origin":"missing", "state":"sent",   "source":"soulseek"
"id":4, "title":"I’ll Be Waiting", "origin":"missing", "state":"failed", "source":"youtube",
        "error":"Couldn't reach Soulseek (see Settings). YouTube is turned off."
```

Cause: `service.try_again` (`backend/bears/modules/downloader/service.py`) only asks the core for
a new Download request (`request_missing` / `request_redownload` / `request_discovery`); nothing
marks request 4 as tried again, and the page (`frontend/src/modules/downloader/index.tsx`, the
Finished list) shows **Try again** on every `failed` row. So request 4 can be tried again a second
time, even after request 5 was sent.

Open questions for triage: drop a tried-again request from Finished (it's history: the new
request's **What was tried** already carries its Soulseek files), or keep it and show "Tried
again" in place of the button? The same for a Library or Discovery row's **Retry**, which also
goes through the core request.
