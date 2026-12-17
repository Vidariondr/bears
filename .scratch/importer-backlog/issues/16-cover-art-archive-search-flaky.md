# 16: Cover Art Archive cover search fails intermittently

**What's wrong:** in the Change cover modal, the Cover Art Archive often fails ("Couldn't search
Cover Art Archive just now"). Its search goes through a MusicBrainz release search, which answers
503 when rate-limited (MusicBrainz allows about 1 request a second) or times out. Bears doesn't
retry or space its MusicBrainz calls. A timeout is logged with an empty message
(`Cover Art Archive cover search failed: `), because `str()` of an httpx timeout is empty.

**Blocked by:** None

**Status:** needs-triage

Seen 2026-12-17, manual test environment, commit `dbdcad4`. Three cover searches in a row,
2 s apart: "Sine Collective Test Tones" failed, "Nine Inch Nails The Slip" failed with 503,
"Komiku It's time for adventure" failed with an empty message. A minute later the same
MusicBrainz release search from inside the container returned 24 releases in 0.7 s. The matcher's
MusicBrainz calls hit the same limit (a `503` on a recording search was logged the same session).

- [ ] Cover search survives a single MusicBrainz 503 or timeout (retry with backoff, or a shared
      rate limit for all MusicBrainz calls)
- [ ] Failures are logged with the exception type, so a timeout isn't a blank line

## Comments

> *From manual testing (issue 10), regression case "Chosen cover", step: open Sine Collective –
> Four Forty, Change cover, pick a search result. User's note:*
> "there are no search results. I get "No covers found for “Sine Collective Test Tones”.
> Couldn’t search Cover Art Archive just now. ""
>
> *No results at all was expected online for a made-up album: the test case was wrong to use a
> tone there and now uses a real recording. The Cover Art Archive failure is the bug.*
