"""What to search for a request: `artist title`, without the parts uploads often name
differently (a "feat." credit, a bracketed or dashed suffix such as "(2015 Remaster)" or
"- Live")."""

import re

_FEATURING = re.compile(r"\s+(?:\(|\[)?\b(?:feat\.?|ft\.?|featuring)\s.*$", re.IGNORECASE)
_BRACKETED = re.compile(r"\s*[(\[][^)\]]*[)\]]")
_DASHED = re.compile(r"\s+[-–—]\s+.*$")


def clean(text: str) -> str:
    """`text` without a featuring credit, bracketed parts or a dashed suffix (kept as it was
    when nothing would be left)."""
    cleaned = _FEATURING.sub("", text)
    cleaned = _BRACKETED.sub("", cleaned)
    cleaned = _DASHED.sub("", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned or text.strip()


def search_text(artist: str, title: str) -> str:
    return " ".join(part for part in (clean(artist), clean(title)) if part)
