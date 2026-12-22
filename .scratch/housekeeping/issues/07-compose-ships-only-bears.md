# 07: The production compose ships only Bears

**What's wrong:** `docker-compose.yml` runs Bears with Navidrome and slskd beside it, and since
downloader ticket 01 it refuses to start without `SLSKD_API_KEY`:
`BEARS_SLSKD_API_KEY: ${SLSKD_API_KEY:?set SLSKD_API_KEY in .env (16 to 255 characters)}`
(line 30, again on line 62 for slskd itself). The user decided on 2026-12-22 that the production
compose holds only Bears: Navidrome, slskd and any VPN in front of slskd (they run slskd behind
gluetun) are the user's own containers, and Bears just takes their URLs and keys and shares
folders with them.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

To settle at triage:

- What the compose keeps: the Bears service, its folders (import, library, downloads, state),
  and the env it passes (`BEARS_NAVIDROME_URL`, `BEARS_SLSKD_URL`, `BEARS_SLSKD_API_KEY`, ...)
  with no defaults pointing at sibling services.
- `SLSKD_API_KEY` stops being required: without slskd settings, Soulseek counts as not set up
  ("Soulseek isn't set up (see Settings).", since the downloader review fixes) and requests move
  on to YouTube.
- The README's production section: which folders the user's own slskd must share with Bears
  (slskd's downloads folder = `BEARS_DOWNLOADS_DIR`) and which Navidrome must share (the
  library), replacing the services the compose drops.
- `scripts/manual-env check` (line 268 exports a throwaway `SLSKD_API_KEY`) and
  `docker-compose.manual.yml`, which has no slskd today: whether the manual environment keeps its
  own Navidrome/slskd for testing even though production doesn't.
- `.env.example` (line 28, `SLSKD_API_KEY=`) and the `SOULSEEK_*` variables only slskd reads.
