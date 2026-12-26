"""The disc a track gets when it joins a Library album with no Release track to place it: the
one rule shared by the Library's Move to album (issue 35) and the importer's Accept into a
Library album (issue 39), so Navidrome doesn't split the album into "Disc 0" and "Disc 1"."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class DiscJoin:
    """The disc the track will have, and a warning for the user when it will stand apart."""

    disc: int | None
    warning: str | None = None


def disc_joining(
    album_discs: Iterable[int | None], own: int | None, *, title: str, album: str
) -> DiscJoin:
    """The disc a track whose own disc is `own` takes in an album whose other tracks have
    `album_discs`. A blank disc counts as disc 1. When they all share one disc, the track takes
    it (blank only when they are all blank), whatever it had; with several discs it keeps its
    own, with a warning naming `title` and `album` when that is blank; an album with no other
    tracks leaves it as it is."""
    discs = list(album_discs)
    if len({d or 1 for d in discs}) == 1:
        return DiscJoin(max((d for d in discs if d is not None), default=None))
    if discs and own is None:
        return DiscJoin(
            None,
            f"“{title}” has no disc number, so Navidrome will show it as Disc 0 in “{album}”. "
            "Set one in the track's Disc field after the move.",
        )
    return DiscJoin(own)
