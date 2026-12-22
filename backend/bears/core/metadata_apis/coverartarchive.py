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


def release_group_front_cover_url(release_group_id: str | None) -> str | None:
    """The release group's front cover at 1200px: the archive picks one of its releases' covers,
    so this finds art even when a particular release has none. None without an id."""
    if not release_group_id:
        return None
    return f"{COVER_ART_ARCHIVE_BASE_URL}/release-group/{release_group_id}/front-1200"


def release_image_url(release_id: str | None, image_id: int | None, size: int = 250) -> str | None:
    """One image of a release, by its archive id (ListenBrainz's `caa_id`), as a `size`px
    thumbnail (250, 500 or 1200); None without both ids."""
    if not release_id or not image_id:
        return None
    return f"{COVER_ART_ARCHIVE_BASE_URL}/release/{release_id}/{image_id}-{size}.jpg"
