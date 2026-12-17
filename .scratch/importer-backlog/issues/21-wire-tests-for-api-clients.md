# 21: No test sees what the metadata API clients actually send

**What's wrong:** issue 14's bug (`meta=recordings%2Breleasegroups`) passed 330+ tests and the
smoke check, because every Candidate source test passes in a fake client function and the smoke
check uses fake Candidate sources. Only the real-API manual test caught it. Issue 14 added a wire
test for `acoustid.lookup_fingerprint` only (an optional keyword-only `transport` the test fills
with an httpx `MockTransport`); every other outbound client is still unchecked at the wire, and
the code review noted the `transport` parameter is a one-off.

**Blocked by:** None

**Status:** needs-triage

Clients with no wire test (2026-12-17, commit `cb44e42`):

- `bears.core.metadata_apis.musicbrainz`: `lookup_recording` (sends
  `inc=releases+artist-credits`, which httpx encodes as `%2B`; MusicBrainz happens to accept
  that, checked 2026-12-17 in issue 18), `search_releases`, `search_recordings`, and its
  `User-Agent` (MusicBrainz requires a contact)
- `bears.core.metadata_apis.itunes.search`, `bears.core.metadata_apis.deezer` (`search_track`,
  `search_album`, `get_playlist`)
- `bears.core.covers`' own httpx client (cover search and download)
- `bears.core.navidrome_client.NavidromeClient` (scan trigger)

Open question for triage: an optional `transport` on every function (as in `acoustid`), or one
shared seam (a module-level client factory in `core`) the tests swap once?

- [ ] Every outbound HTTP client in `bears.core` has a test asserting the request it sends
      (URL, raw query string, required headers) through an httpx `MockTransport`
- [ ] The clients share one way of injecting the transport

## Comments

> *From the retro on issue 14 (2026-12-17):* the class of bug issue 14 was ("unit tests fake the
> client, so none of them saw the real query string") is open for every other client.
