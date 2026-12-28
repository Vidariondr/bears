Type: research
Status: resolved

# What do the metadata APIs' terms require of a public, self-hosted Bears?

## Question

[What do Bears's dependencies' licenses allow?](07-dependency-licenses.md) found that Deezer
needs an approved application and forbids local copies of Content (covers included), that
iTunes artwork may only be used to promote the store, and that Discogs' terms couldn't be
fetched (403). Bears calls all three from `bears/core/metadata_apis/` and
`bears/core/cover_search.py`, and then writes covers and tags into the user's own library files.

For each of **Deezer** (public API, no key), **iTunes Search API**, and **Discogs** (API terms
and data licence, read in a browser or from an archived copy), find out:

- what the terms allow a self-hosted, open-source client run by each end user (not a hosted
  service) to do: search, read metadata, download a cover and embed or save it locally;
- who the terms bind: the project that publishes the code, or each user who runs it with their
  own (or no) credentials;
- what an app must do to stay compliant (registration, attribution, rate limits, a User-Agent,
  caching windows);
- how comparable open-source taggers (beets, MusicBrainz Picard, Lidarr, Harmony, etc.) use the
  same APIs and what, if anything, they say about it.

Record facts with their source and date; make no launch recommendation (that's
[Which metadata-API terms block launch?](16-metadata-terms-at-launch.md)).

## Answer

Findings: `docs/research/metadata-api-terms.md` on branch `research/metadata-api-terms`
(commit `e431ce6`, never merged). Sources checked 2026-12-28.

- **Deezer** (terms updated 2026-10-27, stricter than before): access only through an approved
  app, and new API access for private individuals is closed since 2025; the keyless endpoints
  Bears calls still answer. The terms bind the "Developer", and using the Services also counts
  as agreeing. They forbid commercial use, any local copy of Content (covers count as Content),
  playing recordings outside Deezer's Widget (Bears plays 30 s previews in its own player),
  AI/TDM use, and association with unauthorized downloading. No published rate limit.
- **iTunes Search API**: no key or registration. Search and ID lookup for mapping a library are
  named uses. Album art is promo content, only to promote the store, beside a "Download on
  iTunes" badge, and removed on request. About 20 calls/min.
- **Discogs** (terms updated 2025-05-27): binds whoever calls the API. Bears sends each user's
  own token, if set. Text data is CC0; images are Restricted (personal, non-commercial, no
  transfer). No storing Content longer than needed, and data shown must be at most 6 h stale.
  Required: a not-affiliated/trademark notice, "Data provided by Discogs" with a link next to
  the data shown, a unique User-Agent, 60 req/min. Bears has no attribution for any of the
  three today.
- **Comparable tools**: beets (keyless Deezer, iTunes covers on by default, a project Discogs
  key), a Picard plugin, Harmony and Navidrome (keyless Deezer on by default) all use these
  APIs; none of their docs address the terms.
