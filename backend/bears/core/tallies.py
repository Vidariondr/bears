"""Picking the value most of a group share (an album's tracks, an Incoming album's files)."""

from collections import Counter
from collections.abc import Hashable, Iterable


def most_common[T: Hashable](values: Iterable[T | None]) -> T | None:
    """The value that comes up most often, Nones skipped; the first seen wins a tie. None when
    nothing is left."""
    counts = Counter(v for v in values if v is not None)
    return counts.most_common(1)[0][0] if counts else None


def most_common_filled[T: Hashable](values: Iterable[T | None]) -> T | None:
    """`most_common`, blank strings skipped too."""
    return most_common(v for v in values if v != "")
