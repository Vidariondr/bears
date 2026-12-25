"""The fields Bears reads from each recorded reply (`fixtures/http/`), by the Candidate sources
and cover search sources in the importer. The recordings have them (`test_recorded_responses`),
and the live test checks the real services still send them, so a recording that has drifted from
the real service shows up there."""

from typing import Any

# A recording lookup's Releases, each with the recording's medium and track (`inc=media`).
# A Release's status is left out: MusicBrainz omits it on some, which ranks them as unofficial.
_RECORDING_LOOKUP = (
    "releases.0.id",
    "releases.0.title",
    "releases.0.date",
    "releases.0.release-group.primary-type",
    "releases.0.release-group.secondary-types",
    "releases.0.media.0.position",
    "releases.0.media.0.tracks.0.position",
    "releases.0.media.0.tracks.0.id",
)

# A recording search's recordings, each Release with its medium and track. (A search leaves
# out a release group's secondary-types when there are none, so they aren't required here.)
_RECORDING_SEARCH = (
    "id",
    "title",
    "score",
    "artist-credit.0.name",
    "releases.0.id",
    "releases.0.title",
    "releases.0.date",
    "releases.0.release-group.primary-type",
    "releases.0.media.0.position",
    "releases.0.media.0.track-offset",
    "releases.0.media.0.track.0.id",
)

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
    "deezer/search_track": (
        "data",
        (
            "title",
            "title_short",
            "title_version",
            "duration",
            "preview",
            "artist.name",
            "album.title",
            "album.cover_xl",
            # Discovery's Search rows.
            "id",
            "artist.id",
            "album.id",
            "album.cover_medium",
        ),
    ),
    "deezer/track": (None, ("id", "title", "preview", "duration", "artist.name", "album.title")),
    "deezer/search_album": (
        "data",
        ("id", "title", "record_type", "artist.id", "artist.name", "cover_medium", "cover_xl"),
    ),
    "deezer/album": (
        None,
        (
            "id",
            "title",
            "release_date",
            "record_type",
            "nb_tracks",
            "cover_medium",
            "artist.id",
            "artist.name",
            "tracks.data.0.id",
            "tracks.data.0.title",
            "tracks.data.0.duration",
            "tracks.data.0.artist.name",
        ),
    ),
    "deezer/search_album_fielded": (
        "data",
        ("id", "title", "nb_tracks", "record_type", "artist.name", "cover_xl"),
    ),
    "deezer/album_tracks": (
        "data",
        ("id", "title", "track_position", "disk_number", "duration", "isrc", "artist.name"),
    ),
    "deezer/search_artist": ("data", ("id", "name", "picture_medium")),
    "deezer/artist": (None, ("id", "name", "picture_medium")),
    "deezer/artist_top": (
        "data",
        ("id", "title", "duration", "artist.id", "artist.name", "album.id", "album.title"),
    ),
    "deezer/artist_albums": (
        "data",
        ("id", "title", "record_type", "release_date", "cover_medium"),
    ),
    "discogs/search_releases": ("results", ("title", "cover_image")),
    "musicbrainz/search_recordings": (
        "recordings",
        _RECORDING_SEARCH,
    ),
    "musicbrainz/search_recordings_nin": (
        "recordings",
        _RECORDING_SEARCH,
    ),
    "musicbrainz/search_releases": (
        "releases",
        ("id", "title", "release-group.id", "artist-credit.0.name"),
    ),
    # Find Release and an Incoming album's Release search (`core.library.release_search`).
    "musicbrainz/search_releases_fielded": (
        "releases",
        (
            "id",
            "title",
            "date",
            "status",
            "track-count",
            "artist-credit.0.name",
            "release-group.primary-type",
            "media.0.format",
        ),
    ),  # fmt: skip
    # A Release's tracklist (`core.library.releases.fetch_tracklist`).
    "musicbrainz/lookup_release": (
        None,
        (
            "title",
            "date",
            "artist-credit.0.name",
            "release-group.primary-type",
            "media.0.position",
            "media.0.tracks.0.id",
            "media.0.tracks.0.position",
            "media.0.tracks.0.title",
            "media.0.tracks.0.length",
            "media.0.tracks.0.artist-credit.0.name",
            "media.0.tracks.0.recording.id",
        ),
    ),  # fmt: skip
    "musicbrainz/lookup_recording": (
        None,
        _RECORDING_LOOKUP,
    ),
    "musicbrainz/lookup_recording_e": (
        None,
        _RECORDING_LOOKUP,
    ),
    # The list's entries carry no tracks; each Playlist's tracks come from `playlist`.
    "listenbrainz/createdfor": ("playlists", ("playlist.identifier", "playlist.date")),
    "listenbrainz/playlist": (
        None,
        (
            "playlist.track.0.title",
            "playlist.track.0.creator",
            "playlist.track.0.album",
            "playlist.track.0.duration",
            "playlist.track.0.identifier.0",
        ),
    ),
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
