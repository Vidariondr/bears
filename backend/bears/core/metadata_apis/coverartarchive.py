"""Cover Art Archive (coverartarchive.org): release cover art keyed by MusicBrainz release id.

No request is made here: the front-cover URL is built from the release id, and the browser (or
Accept) fetches it. The archive answers 404 when a release has no front cover, so every consumer
must treat the image as optional."""

COVER_ART_ARCHIVE_BASE_URL = "https://coverartarchive.org"


def front_cover_url(release_id: str | None) -> str | None:
    """The release's front cover at 1200px (the archive's largest thumbnail), or None without a
    release id."""
    if not release_id:
        return None
    return f"{COVER_ART_ARCHIVE_BASE_URL}/release/{release_id}/front-1200"
