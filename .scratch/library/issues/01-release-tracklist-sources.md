Type: research
Status: resolved

# Which Candidate sources return a Release's full tracklist

## Question

Which of MusicBrainz, Deezer and iTunes can return a Release's full tracklist (titles, disc/track numbers, recording ids or ISRCs), looked up by which id, with what rate limits? This feeds Missing tracks and the Release link.

## Answer

Resolved 2026-12-18 by a research subagent. Full findings: `docs/research/release-tracklist-sources.md`
on branch `research/release-tracklist-sources` (never merged).

- **MusicBrainz** is the only source that does everything: a Release's full tracklist
  (`release/<MBID>?inc=recordings+isrcs`: disc/track numbers, lengths, recording ids, ISRCs) and
  every Release a recording is on (`release?recording=<MBID>`, pages of 100). Name-only search
  finds the album but picking the edition needs filters (track count, status, date). No auth,
  1 req/s, frequent 503s. An ISRC lookup returns recordings without their Releases (two calls).
- **Deezer**: full tracklist with ISRCs via `album/<id>/tracks?limit=200` (default page 25);
  a track leads to only one album; fielded search `artist:"…" album:"…"` is precise. No auth.
- **iTunes**: full tracklist via `lookup?id=<collectionId>&entity=song&limit=200` (default
  50), no ISRCs, no ISRC lookup; a track leads to only one album; ~20 calls/min.
- Found in passing: the importer's MusicBrainz `lookup_recording` uses `inc=releases`, which
  caps at 25 Releases (a 47-Release recording returned 25).
