"""The text a request is searched for, on Soulseek and on YouTube alike: `artist title` with
credits ("feat. X") taken out of both and bracketed or dashed suffixes out of the title."""

import re
import unicodedata

from bears.modules.downloader.store import Target


def fold(text: str) -> str:
    """Lower case without accents: "Café" -> "cafe"."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", fold(text))


_CREDIT_IN_BRACKETS = re.compile(
    r"[(\[{]\s*(?:feat\.?|ft\.?|featuring|with)\s[^)\]}]*[)\]}]?", re.I
)
_CREDIT = re.compile(r"\b(?:feat\.?|ft\.?|featuring)\s.*?(?=[()\[\]{}]|\s[-–—]\s|$)", re.I)
_BRACKETS = re.compile(r"\([^)]*\)?|\[[^\]]*\]?|\{[^}]*\}?")
_DASHED_SUFFIX = re.compile(r"\s+[-–—]\s.*$")


def without_credits(text: str) -> str:
    return _CREDIT.sub(" ", _CREDIT_IN_BRACKETS.sub(" ", text))


def clean_title(title: str) -> str:
    """The title without credits, bracketed parts or a dashed suffix: "Song (feat. X) [Live] -
    2011 Remaster" -> "Song". The title as it was when nothing would be left."""
    cleaned = _DASHED_SUFFIX.sub("", _BRACKETS.sub(" ", without_credits(title)))
    cleaned = " ".join(cleaned.split())
    return cleaned if words(cleaned) else " ".join(title.split())


def clean_artist(artist: str) -> str:
    return " ".join(without_credits(artist).split()) or artist


def search_text(target: Target) -> str:
    return f"{clean_artist(target.artist)} {clean_title(target.title)}"
