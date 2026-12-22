# 05: ListenBrainz sometimes answers with a "Verifying your browser" page

**What's wrong:** `GET https://api.listenbrainz.org/1/playlist/{mbid}` sometimes returns
`200 text/html` "Verifying your browser" instead of the JSON. Bears then shows "Couldn't reach
ListenBrainz, so these playlists may be out of date." and keeps what it already stored, so a new
Playlist can be missing until a later check. `backend/bears/core/http.py` sends the `listenbrainz`
service no descriptive User-Agent (`bears_user_agent` is False; MusicBrainz and Discogs have it).

**Blocked by:** None

**Category:** bug

**Status:** needs-triage

## Found by the agent before /manual-test

Checked 2026-12-22 against `f9ab5dd` and the live API, user LB_USER: the bot check came back
every time with curl's default User-Agent, and 2 of 4 times with `python-httpx/0.28.1` (Bears'
client), while `/user/{name}/playlists/createdfor` returned JSON.

During the run on `24496dd` the first check failed differently, a 500 from ListenBrainz (Bears'
log):

```
ListenBrainz check failed: HTTPStatusError 500 from api.listenbrainz.org/1/user/LB_USER/playlists/createdfor
job 876d1700-1ecd-4ccb-8a6b-d7b1ff750a0c (discovery.refresh) failed
```

The next Refresh worked. The log also prints a full traceback for each `CheckFailed`, which is
an expected outcome.

Open questions for triage: does a descriptive User-Agent (with `APP_CONTACT`, like MusicBrainz)
stop the bot check? Measure it before deciding. Should a failed check retry once (a 500, or HTML
where JSON was expected)?
