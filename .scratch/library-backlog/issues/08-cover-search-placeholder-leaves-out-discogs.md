# 08: The cover search box's placeholder leaves Discogs out

**What to build:** Found by the agent in launch 07's manual test (2026-12-29, `517648d`): the
Change cover search box reads "Search iTunes/Deezer/Cover Art Archive for album covers…"
(`frontend/src/shared/CoverSearch.tsx:60`), but with `BEARS_DISCOGS_TOKEN` set the search also
asks Discogs, and Discogs tiles show among the results ("Data provided by Discogs", launch 07).
It was already so before launch 07. The same box serves the importer's Change cover.

Open for triage: name Discogs only when a token is set, or drop the list of sources from the
placeholder.

**Blocked by:** None

**Status:** needs-triage

**Category:** enhancement
