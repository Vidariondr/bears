"""Whether two tracks are the same track, the way Discovery compares a Playlist track with a
Library track (In Library) and with a Download request: kept in core because the request side
lives here (`download_requests`) and stores the key."""

from bears.core.library.grouping import normalised


def match_key(artist: str | None, title: str | None) -> str:
    """A track's artist + title as Bears compares them (`normalised`): "Song" and "song" agree;
    "Song (Live)", or "Song" by another artist, don't."""
    return f"{normalised(artist)}\n{normalised(title)}"


def same_track(mbid_a: str | None, key_a: str, mbid_b: str | None, key_b: str) -> bool:
    """Whether two tracks, each its recording MBID (or None) and `match_key`, are the same track:
    when both have a recording MBID, the MBIDs decide (two recordings of one song, a studio take
    and a live one, are different tracks whatever their names); otherwise the keys do."""
    if mbid_a and mbid_b:
        return mbid_a == mbid_b
    return key_a == key_b
