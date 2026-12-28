Type: research
Status: claimed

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
