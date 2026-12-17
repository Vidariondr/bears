# 12: Discogs as a cover search source

**What to build:** add Discogs to the cover search in the "Change cover" modal (issue 07). Discogs often has covers for obscure and vinyl-only releases that iTunes, Deezer and the Cover Art Archive lack. It needs a personal access token, so it is a new credential in `.env`, and the source is skipped when no token is set.

**Blocked by:** 07, specifically `.scratch/cover-art/issues/06-cover-search.md`

**Status:** needs-triage

- [ ] With a Discogs token configured, cover search results include Discogs images, labelled with source and resolution
- [ ] Without a token, cover search works as before and doesn't mention Discogs
