# 05: Artists in Search results, and the artist page

**What to build:** an **Artists** group at the top of the results: a scrolling row of 6 round
pictures with names and "In Library", "Show more" for the rest. A picture opens the artist page:
"← Back", the header (round picture, name, release count, In Library), **Top songs** (Deezer's
top 10, rows without the artist column, tickable), then **Albums**, **EPs** and **Singles** as
wrapping grids of cards (title, year, In Library), newest first. A card opens the album page
(04). Artist names on track rows and on the album page link to the artist page. Spec:
`.scratch/discovery-search/spec.md` (Decisions "Artist page", Layout, Deezer facts). Layout:
variant A's artist page (`/discovery?variant=A&q=pixies&artist=652` on the prototype branch).

**Blocked by:** 04

**Status:** resolved (implemented 2026-12-24; manual check pending)

- [x] The artist page has its own URL with Deezer's artist id; Back works step by step
      (results → artist → album and back).
- [x] Deezer: `GET /search/artist?q=`, `GET /artist/{id}`, `GET /artist/{id}/top?limit=10`,
      `GET /artist/{id}/albums`, following `next` until the discography is complete. Groups by
      `record_type` (`album`, `ep`, `single`); `compile` is left out. Sorted by `release_date`,
      newest first, as Deezer dates them (a 2026 remaster sorts as 2026: decided, revisit after
      real use).
- [x] Artist In Library: the Library has that name as an album artist, normalised as track
      matching is. Album cards on the artist page use 04's album rule with the artist's name.
- [x] Top songs rows download like any Search row; their `album` is Deezer's album of the track.
- [x] One search now makes three Deezer calls (artists, albums, tracks), in parallel; the same
      "Couldn't reach Deezer" handling, an empty group left out.
- [x] Tests: recorded fixtures (an artist with more than one page of albums, or a fixture
      with `next` set) and `-m live` checks for the four artist endpoints.
- [x] Smoke: search, open an artist, see Top songs and the three groups, open an album from a
      card, follow an artist link from a track row.
