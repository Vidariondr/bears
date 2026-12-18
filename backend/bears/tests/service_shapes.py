"""The fields Bears reads from each recorded reply (`fixtures/http/`), by the Candidate sources
and cover search sources in the importer. The recordings have them (`test_recorded_responses`),
and the live test checks the real services still send them, so a recording that has drifted from
the real service shows up there."""

from typing import Any

# Recording name → (the list Bears reads entries from, or None for the reply itself; the dotted
# paths it reads in an entry; a number in a path indexes a list).
SHAPES: dict[str, tuple[str | None, tuple[str, ...]]] = {
    "itunes/search_song": (
        "results",
        (
            "trackName",
            "artistName",
            "collectionName",
            "trackNumber",
            "discNumber",
            "releaseDate",
            "artworkUrl100",
        ),
    ),
    "itunes/search_album": ("results", ("artistName", "collectionName", "artworkUrl100")),
    "deezer/search_track": ("data", ("title", "artist.name", "album.title", "album.cover_xl")),
    "deezer/search_album": ("data", ("title", "artist.name", "cover_xl")),
    "musicbrainz/search_recordings": (
        "recordings",
        ("id", "title", "score", "artist-credit.0.name", "releases.0.id", "releases.0.title"),
    ),
    "musicbrainz/search_releases": (
        "releases",
        ("id", "title", "release-group.id", "artist-credit.0.name"),
    ),
    "musicbrainz/lookup_recording": (None, ("releases.0.id", "releases.0.title")),
    "acoustid/lookup": (
        "results",
        (
            "score",
            "recordings.0.id",
            "recordings.0.title",
            "recordings.0.artists.0.name",
            "recordings.0.releasegroups.0.title",
        ),
    ),
}


def _has(value: Any, path: str) -> bool:
    for part in path.split("."):
        if isinstance(value, list):
            if not part.isdigit() or int(part) >= len(value):
                return False
            value = value[int(part)]
        elif isinstance(value, dict) and part in value:
            value = value[part]
        else:
            return False
    return value is not None


def missing_fields(name: str, reply: Any) -> list[str]:
    """The fields of `SHAPES[name]` the reply's first entry lacks (all of them if it has no
    entries)."""
    list_key, paths = SHAPES[name]
    entry = reply
    if list_key is not None:
        entries = reply.get(list_key) or []
        if not entries:
            return [f"{list_key}: no entries"]
        entry = entries[0]
    return [path for path in paths if not _has(entry, path)]
