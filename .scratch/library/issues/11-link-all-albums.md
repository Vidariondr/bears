Type: grilling
Status: resolved

# Link all albums in one job

## Question

Is a user-started "Link all albums" job wanted, which links only the albums whose match is
unambiguous and leaves the rest for hand linking (**Where an album's Release link is stored**:
never in the background, hand-linked on demand)? What counts as unambiguous: an exact
tracklist match (titles, count, order, durations within a tolerance) with exactly one
Release left, or does an exact match still pick the wrong reissue too often (the same
tracklist on an original and a remaster)? Which sources does it ask (MusicBrainz only, or
Deezer too), how does it respect their rate limits over thousands of albums, and how does the
user review or undo what it linked (Linking never changes the files, so is a link even an
Undo-able edit)?

## Answer

Resolved 2026-12-18 (grilling with the user).

1. **Wanted, as proposals confirmed in bulk.** "Link all albums" is a user-started job that
   never links anything itself: it stores a **Proposed Release** per album, and the user
   confirms them. This keeps **Where an album's Release link is stored** intact (nothing linked
   without the user's pick).
2. **Unambiguous = the files fit inside the Release.** Every file matches a Release track at
   the same disc/track number, title equal after normalisation, length within ±3 s; the Release
   may have more tracks (they become Missing tracks). Among fitting Releases: fewest tracks
   wins (standard over deluxe); if the rest share the same recordings, pick Official, then the
   year matching the files' date tag, then earliest, shown as "1 of N identical editions"; if
   they differ in recordings, the album is ambiguous and left for hand linking.
3. **Sources: MusicBrainz first, Deezer as fallback**, same fit rules, only for albums with no
   unambiguous MusicBrainz match (only a MusicBrainz link can be written to the files).
4. **Which albums**: only those with no link (no tag id, no database link); hand-linked albums
   are never touched. Albums tried without a confident match are remembered and skipped on the
   next run unless the user picks "Retry skipped".
5. **Rate limits and duration**: `bears.core.http` already paces every service process-wide
   (MusicBrainz 1/s, user-waiting calls first), so the job just queues behind it. About 1 search
   + up to 5 tracklist lookups per album (only results with at least the files' track count),
   ≈6 s/album on MusicBrainz, ~3 h for 2,000 albums. Each proposal is saved as soon as found;
   progress (albums done / total) on the Library screen; cancellable; resumes after a restart
   from the `jobs` table; the review list works while the job runs.
6. **No Undo; Unlink instead.** A link changes no tags or paths, so linking (by hand or bulk) is
   not an edit in the edit history. Every linked album has "Unlink". After "Link checked", the
   confirmed rows stay visible as "Linked · Unlink" until the user leaves the page. No batch
   undo.
7. **Review list = a filter on the album table** ("Release proposed"): checkbox (unambiguous
   ones pre-checked), the Proposed Release (with "1 of N identical editions"), how many Missing
   tracks it adds; expanding the row shows the Release's tracklist next to the files, like the
   hand-link preview. Ambiguous albums get "Choose…", which opens Link Release starting from the
   job's search results. One "Link checked" button.
8. **Stale proposals are dropped** when the album changes before confirmation (a Library scan
   finds tracks added, removed or retagged, a Bears edit, or a hand link); the next run proposes
   again. Otherwise no expiry.

Glossary: added **Proposed Release**.
