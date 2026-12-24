# 04: Albums in Search results, and the album page

**What to build:** an **Albums** group in the results (above Tracks): a scrolling row of 6 cover
cards (title, artist, "In Library"), "Show more" turning it into a wrapping grid of all of them.
A card opens the album page: "← Back", the header (cover, record type, title, artist, year,
"N of M in Library"), "Tick all not in Library", and its tracks as numbered rows without the
album column. Album names on track rows link to the album page. Spec:
`.scratch/discovery-search/spec.md` (Decisions "Album page", "In Library for cards", Layout,
Deezer facts). Layout: variant A's album page (`/discovery?variant=A&q=pixies&album=106387` on
the prototype branch).

**Blocked by:** 03

**Status:** resolved (implemented 2026-12-24; manual check pending)

- [x] The album page has its own URL with Deezer's album id; Back returns to the results it was
      opened from, and the box keeps the query.
- [x] Deezer: `GET /search/album?q=` for the group, `GET /album/{id}` for the page, through
      `bears.core.http`. The embedded tracks have no `track_position` or `disk_number`
      (checked 2026-12-24 on album 106387): list order is the album order and a multi-disc
      album is one list, numbered 1..N.
- [x] Album card In Library: the Library has an album with the same album artist + album title,
      normalised as track matching is (no per-album Deezer call). "Doolittle (Remastered)"
      against a Library "Doolittle" is not marked (accepted gap); tests cover a match and that
      near-miss.
- [x] "N of M in Library" counts the page's rows that are In Library.
- [x] Downloads from the album page send that album's title as each request's `album`.
- [x] One search now makes two Deezer calls (albums, tracks), in parallel; if either fails the
      page shows "Couldn't reach Deezer". A group with no hits is left out.
- [x] Tests: recorded fixtures and a `-m live` check for `/search/album` and `/album/{id}`.
- [x] Smoke: search, open an album from a card, see "N of M in Library", tick all not in Library,
      download; Back returns to the results.
