"""Whether two tracks are the same track, the way Discovery compares a Playlist track with a
Library track (In Library) and with a Download request: kept in core because the request side
lives here (`download_requests`) and stores the key."""

from bears.core.library.grouping import normalised


def match_key(artist: str | None, title: str | None) -> str:
    """A track's artist + title as Bears compares them (`normalised`): "Song" and "song" agree;
    "Song (Live)", or "Song" by another artist, don't."""
    return f"{normalised(artist)}\n{normalised(title)}"
