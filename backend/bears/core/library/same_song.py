"""In Library's rule: whether a Discovery track (a Playlist or Search track) is a Library file's
song. They are when they share a credited artist and have the same title, once featured-artist
credits, typography and accents are set aside (`docs/matching.md`). Kept in core so every
Discovery title comparison (In Library, the preview) uses one rule. Download requests and
Verification keep `match_key` / `same_track`: their keys are stored."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from bears.core.library.grouping import normalised

# How a credit joins its artists: "A feat. B", "A & B", "A, B", "A; B", "A / B", "A x B",
# "A vs. B", "A • B" (Navidrome's joiner). Not "and"/"with", which are as often part of one name.
CREDIT_JOINS = re.compile(
    r"\s+(?:feat\.?|ft\.?|featuring|vs\.?|x|&|\+|•)\s+|\s*[,;/]\s+", re.IGNORECASE
)

# A featured-artist credit inside a title: a bracketed group starting with one of these words
# ("Song (feat. B)", "Song [with B]"), or an unbracketed "Song feat. B" up to the next bracket.
_BRACKETED_CREDIT = re.compile(
    r"\s*[(\[]\s*(?:feat\.?|ft\.?|featuring|with)\s[^)\]]*[)\]]", re.IGNORECASE
)
_TRAILING_CREDIT = re.compile(r"\s+(?:feat\.|ft\.|featuring)\s[^(\[]*", re.IGNORECASE)

_TYPOGRAPHY = str.maketrans({"’": "'", "‘": "'", "”": '"', "“": '"'} | dict.fromkeys("‐‑–—", "-"))


def folded(value: str | None) -> str:
    """A name as In Library compares it: curly quotes and dashes made plain, accents dropped
    ("España Cañi" → "espana cani"), then `normalised`."""
    decomposed = unicodedata.normalize("NFKD", (value or "").translate(_TYPOGRAPHY))
    return normalised("".join(c for c in decomposed if not unicodedata.combining(c)))


def credited_artists(credit: str | None, separate: Iterable[str] | None = None) -> frozenset[str]:
    """The artists a credit names, `folded`: the whole credit (a band name like "Simon &
    Garfunkel" keeps itself), each artist it joins (`CREDIT_JOINS`), and a file's Separate
    artists."""
    names = [credit or "", *CREDIT_JOINS.split(credit or ""), *(separate or [])]
    return frozenset(name for name in map(folded, names) if name)


def title_key(title: str | None) -> str:
    """A title without its featured-artist credits, `folded`: "Burning Down (with Joe Jonas)" and
    "Changes feat. Talent" → "burning down", "changes". Other groups stay: "(Remix)", "(Live)"."""
    text = (title or "").translate(_TYPOGRAPHY)
    return folded(_TRAILING_CREDIT.sub("", _BRACKETED_CREDIT.sub("", text)))


@dataclass(frozen=True)
class SongName:
    """A track's credited artists (`credited_artists`) and title (`title_key`)."""

    artists: frozenset[str]
    title: str

    def pairs(self) -> list[tuple[str, str]]:
        """Each (artist, title) pair this song is found under: two songs are the same when they
        share one."""
        return [(artist, self.title) for artist in sorted(self.artists)] if self.title else []


def song_name(
    artist: str | None, title: str | None, separate_artists: Iterable[str] | None = None
) -> SongName:
    return SongName(credited_artists(artist, separate_artists), title_key(title))


def same_song(a: SongName, b: SongName) -> bool:
    """Whether two tracks are one song by name: a shared artist and the same title. No length
    check (a Trimmed file is still the song); recording MBIDs, when both sides have one, are the
    caller's to compare first."""
    return bool(a.title) and a.title == b.title and bool(a.artists & b.artists)
