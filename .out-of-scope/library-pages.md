# Numbered pages in the Library

The Library's album list grows with **Load more**: each next 100 albums goes under the last ones,
fetched by cursor (`GET /api/library/albums`, `next_cursor`). Bears doesn't split the list into
numbered pages (page 3 of 12, Previous / Next, jumping to a page).

## Why this is out of scope

The request came from lag that turned out not to be Bears. While #40 (the first scan's list
reloads) was being triaged, the maintainer asked for pages ("better than loading a lot on the
same page anyway"). Then #45 found that the slowness on the Library page came from a browser
extension's autofill (Surfshark), not from the number of rows. With that gone, a long list costs
little:

- **The server side is cheap either way.** Measured at triage (2026-12-31) on synthetic SQLite
  libraries with the real `list_albums`: a 100-album page takes 7 ms at 2,000 albums, 16 ms at
  10,000, 53 ms at 50,000. The sort has no index, so every call already sorts the whole filtered
  table.
- **The page copes with many rows.** Getting tracklists' in-place row refresh already splits
  more than 500 rows on screen into several calls.

Pages, against that, aren't a small change:

- **The Library has no URL state.** For Back and a reload to keep the page, the search, the
  artist and the filter chips would all have to move into the URL first (Discovery's Search
  does this for `?q=`).
- **Edits would reload the current page, not the first one.** An edit, an Undo or a scan
  finishing reloads page one today. With pages, it would have to reload the page you're on, and
  step back when that page no longer exists.
- **Link all's review would change.** Under **Release proposed**, linking albums drops them out
  of the filter, so with offset pages the next batch slides up into the page you're on. What
  "Link checked" counts, where the "Linked · Unlink" rows stay and whether unchecked marks
  survive a page turn would all need new rules.

What triage had found before the request was dropped, in case it comes back:
- **Offsets are affordable.** Jumping to the last page by offset costs 2.6 ms at 2,000 albums,
  10.5 ms at 10,000 and 104 ms at 50,000. A cursor costs 1.5, 3.8 and 12 ms.
- **The proposals, never settled:** page numbers rather than cursors, the whole query in the
  URL, a fixed 100 per page, a page turn closing the open album, and Link all's review kept per
  album across pages.

**Revisit when** the Library feels slow on a real library with no browser extension involved,
and a profile points at the number of rows on the page.

## Prior requests

- #41: "Library: numbered pages instead of Load more" (dropped 2026-12-31)
