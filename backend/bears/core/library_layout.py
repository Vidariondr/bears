"""Renders a library file path from a user-configurable template (see
`settings_store.DEFAULTS["library.layout_template"]`) and a tag dict. Sanitization here is
load-bearing, not cosmetic: tag values can come from external metadata APIs, and get
interpolated directly into a filesystem path, so a crafted value must not be able to escape
`library_dir`."""

import re
import unicodedata
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from bears.core.library.grouping import album_artist_name

_UNSAFE_CHARS = re.compile(r"[\\/\x00]")


# Unicode "format" (e.g. bidi control U+202C) and "control" characters are invisible, carry no
# filesystem meaning, and have shown up in real metadata-API responses — they don't escape
# library_dir like path separators do, but they produce mangled, hard-to-debug filenames. Leave
# whitespace alone even where it technically falls in Cc (e.g. tab) since collapsing it is
# `.strip()`'s job, not this filter's.
def _is_stray_control_char(char: str) -> bool:
    return unicodedata.category(char) in ("Cf", "Cc") and not char.isspace()


def sanitize_component(value: str) -> str:
    value = _UNSAFE_CHARS.sub("_", value)
    value = "".join(c for c in value if not _is_stray_control_char(c))
    value = value.strip().strip(".")
    return value or "_"


class UnusableLayoutError(ValueError):
    """The layout template can't place a track: it doesn't render (unknown field, stray brace)
    or the rendered path would land outside `library_dir` (a template like `../x`). The message
    is technical, for the log."""


def render_library_path(library_dir: Path, template: str, tags: dict[str, Any]) -> Path:
    safe_tags = {
        key: sanitize_component(value) if isinstance(value, str) else value
        for key, value in tags.items()
    }
    try:
        rendered = template.format(**safe_tags)
    except (KeyError, IndexError, ValueError, AttributeError) as exc:
        reason = f"layout template {template!r} doesn't render: {exc!r}"  # exc-text-ok: for logs
        raise UnusableLayoutError(reason) from exc

    library_dir_resolved = library_dir.resolve()
    resolved = (library_dir_resolved / rendered).resolve()
    if not resolved.is_relative_to(library_dir_resolved):
        raise UnusableLayoutError(
            f"rendered library path {resolved} escapes library_dir {library_dir_resolved}"
        )
    return resolved


def layout_tags(tags: dict[str, Any], source_path: Path) -> dict[str, Any]:
    """The tag dict handed to the layout template for a track tagged `tags` whose audio is the
    file at `source_path` (its stem stands in for a missing title, its extension is `ext`), so
    the importer's Accept and the Library's edits always agree on where a track goes. The album
    artist is the one its album is grouped by (`album_artist_name`: a track without an album
    artist tag goes under its Separate album artists, else its first artist)."""
    album_artist = album_artist_name(
        SimpleNamespace(
            album_artist=tags.get("album_artist"),
            album_artists=tags.get("album_artists"),
            artist=tags.get("artist"),
            artists=tags.get("artists"),
        )
    )
    return {
        "album_artist": album_artist or "Unknown Artist",
        "artist": tags.get("artist") or tags.get("album_artist") or "Unknown Artist",
        "album": tags.get("album") or "Unknown Album",
        "track": tags.get("track") or 0,
        "disc": tags.get("disc") or 1,
        "year": tags.get("year") or 0,
        "title": tags.get("title") or source_path.stem,
        "ext": source_path.suffix.lstrip(".").lower(),
    }
