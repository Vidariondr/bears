# 46: Deezer's fielded album search misses albums the plain search finds

**What's wrong:** Find Release (`bears.core.library.release_search`, used by the Library and by
an Incoming album's Release search) asks Deezer with a fielded query. For Pixies / Doolittle it
gets nothing back, while a plain search finds the album. Evidence, recorded 2026-12-25 in
`backend/bears/tests/fixtures/http/deezer/README.md`: "The same fielded search for `"Pixies"` /
`"Doolittle"` answered `{"data": [], "total": 0}` that day while the plain `Pixies Doolittle`
found it: Deezer's advanced search misses some albums". A fallback to the plain search when the
fielded one is empty is one option.

**Blocked by:** None

**Category:** bug

**Status:** needs-triage
