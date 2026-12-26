"""Renders a library file path from a user-configurable template (see
`settings_store.DEFAULTS["library.layout_template"]`) and a tag dict. Sanitization here is
load-bearing, not cosmetic: tag values can come from external metadata APIs, and get
interpolated directly into a filesystem path, so a crafted value must not be able to escape
`library_dir`."""

import re
import string
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from bears.core.library.grouping import album_artist_name

_UNSAFE_CHARS = re.compile(r"[\\/\x00]")
# What Picard's "Windows-compatible file names" replaces: characters Windows refuses in a name.
_WINDOWS_CHARS = re.compile(r'[:*?"<>|]')


@dataclass(frozen=True)
class Layout:
    """How a track's library path is rendered: the `library.layout_template` setting and the
    `library.windows_compatible_names` one (`settings_store.library_layout` reads both)."""

    template: str
    windows_compatible: bool


# Unicode "format" (e.g. bidi control U+202C) and "control" characters are invisible, carry no
# filesystem meaning, and have shown up in real metadata-API responses — they don't escape
# library_dir like path separators do, but they produce mangled, hard-to-debug filenames. Leave
# whitespace alone even where it technically falls in Cc (e.g. tab) since collapsing it is
# `.strip()`'s job, not this filter's.
def _is_stray_control_char(char: str) -> bool:
    return unicodedata.category(char) in ("Cf", "Cc") and not char.isspace()


def sanitize_component(value: str, *, windows_compatible: bool) -> str:
    """One path component from a tag value: with `windows_compatible`, each of `: * ? " < > |`
    becomes `_` as Picard does; then `/`, `\\` and NUL become `_`, stray control characters go,
    and surrounding spaces and dots are stripped."""
    if windows_compatible:
        value = _WINDOWS_CHARS.sub("_", value)
    value = _UNSAFE_CHARS.sub("_", value)
    value = "".join(c for c in value if not _is_stray_control_char(c))
    value = value.strip().strip(".")
    return value or "_"


class UnusableLayoutError(ValueError):
    """The layout template can't place a track: it names a field `layout_tags` doesn't provide,
    it doesn't parse (stray brace, unbalanced or nested `[ ]`, positional field, bad conversion
    or format spec), or the rendered path would land outside `library_dir` (a template like
    `../x`), or it names a folder, not a file (empty, `{album}/`, `{album}/..`). `kind` says
    which (`UNKNOWN_FIELD` with the field's name in `field`, `DOESNT_PARSE`, `OUTSIDE_LIBRARY`,
    `NO_FILE_NAME`), so callers build a plain message from it. The message is technical, for
    the log."""

    UNKNOWN_FIELD = "unknown_field"
    DOESNT_PARSE = "doesnt_parse"
    OUTSIDE_LIBRARY = "outside_library"
    NO_FILE_NAME = "no_file_name"

    def __init__(self, reason: str, kind: str, field: str | None = None):
        super().__init__(reason)
        self.kind = kind
        self.field = field


_FORMATTER = string.Formatter()


def _parts(template: str) -> list[tuple[str, bool]]:
    """The template split into its parts: (format string, optional). `[[` and `]]` are literal
    brackets; a `[ … ]` part is optional; parts don't nest."""
    parts: list[tuple[str, bool]] = []
    text: list[str] = []
    optional = False
    i = 0
    while i < len(template):
        char = template[i]
        if char in "[]" and template[i + 1 : i + 2] == char:
            text.append(char)
            i += 2
            continue
        if char == "[":
            if optional:
                raise _doesnt_parse(template, "an optional part inside another")
            parts.append(("".join(text), False))
            text, optional = [], True
        elif char == "]":
            if not optional:
                raise _doesnt_parse(template, "a ] without its [")
            parts.append(("".join(text), True))
            text, optional = [], False
        else:
            text.append(char)
        i += 1
    if optional:
        raise _doesnt_parse(template, "a [ without its ]")
    parts.append(("".join(text), False))
    return parts


def _doesnt_parse(template: str, what: str) -> "UnusableLayoutError":
    return UnusableLayoutError(
        f"layout template {template!r} has {what}", UnusableLayoutError.DOESNT_PARSE
    )


def _field_names(template: str, text: str) -> list[str]:
    """The fields a part names, by their name alone (`track` for `{track:02d}`)."""
    try:
        return [
            re.split(r"[.\[]", name, maxsplit=1)[0]
            for _, name, _, _ in _FORMATTER.parse(text)
            if name is not None
        ]
    except ValueError as exc:
        reason = f"layout template {template!r} doesn't parse: {exc!r}"  # exc-text-ok: for logs
        raise UnusableLayoutError(reason, UnusableLayoutError.DOESNT_PARSE) from exc


def _kept(template: str, tags: dict[str, Any]) -> str:
    """The template's format string with each optional part whose fields aren't all set left
    out, and the brackets gone."""
    kept = []
    for text, optional in _parts(template):
        names = _field_names(template, text)
        for name in names:
            if name and not name.isdigit() and name not in tags:
                raise UnusableLayoutError(
                    f"layout template {template!r} names an unknown field {name!r}",
                    UnusableLayoutError.UNKNOWN_FIELD,
                    field=name,
                )
        if optional and any(tags.get(name) in (None, "") for name in names):
            continue
        kept.append(text)
    return "".join(kept)


def render_library_path(library_dir: Path, layout: Layout, tags: dict[str, Any]) -> Path:
    """Where the layout puts a track with these `tags` (`layout_tags`' fields). A template part
    in `[ … ]` renders only when every field in it has a value (an empty string has none);
    otherwise it is left out, its text too. `[[` and `]]` are literal brackets."""
    template = layout.template
    # An empty value stays empty, so an optional part can tell it has none.
    safe_tags = {
        key: sanitize_component(value, windows_compatible=layout.windows_compatible)
        if isinstance(value, str) and value
        else value
        for key, value in tags.items()
    }
    kept = _kept(template, safe_tags)
    try:
        rendered = kept.format(**safe_tags)
    except (KeyError, IndexError, ValueError, AttributeError, TypeError) as exc:
        reason = f"layout template {template!r} doesn't render: {exc!r}"  # exc-text-ok: for logs
        if isinstance(exc, KeyError):
            raise UnusableLayoutError(
                reason, UnusableLayoutError.UNKNOWN_FIELD, field=str(exc.args[0])
            ) from exc
        raise UnusableLayoutError(reason, UnusableLayoutError.DOESNT_PARSE) from exc

    library_dir_resolved = library_dir.resolve()
    resolved = (library_dir_resolved / rendered).resolve()
    if not resolved.is_relative_to(library_dir_resolved):
        raise UnusableLayoutError(
            f"rendered library path {resolved} escapes library_dir {library_dir_resolved}",
            UnusableLayoutError.OUTSIDE_LIBRARY,
        )
    if resolved == library_dir_resolved or rendered.split("/")[-1].strip() in ("", ".", ".."):
        raise UnusableLayoutError(
            f"rendered library path {rendered!r} names a folder, not a file",
            UnusableLayoutError.NO_FILE_NAME,
        )
    return resolved


def check_layout_template(library_dir: Path, template: str) -> None:
    """Raise `UnusableLayoutError` if `template` can't place a track: renders it against sample
    tags with every field `layout_tags` gives, of the types it gives them: once with the fields
    that can be empty left empty, once with them set, so an optional part is checked too."""
    layout = Layout(template, windows_compatible=True)
    sample = layout_fields()
    render_library_path(library_dir, layout, sample)
    render_library_path(library_dir, layout, {**sample, **_SET_WHEN_PRESENT})


# A value for each field `layout_tags` leaves empty when the track has none.
_SET_WHEN_PRESENT = {"album_comment": "Comment", "disc_of_many": 2}


def layout_fields() -> dict[str, Any]:
    """Sample tags with every field the layout template may use, in `layout_tags`' order."""
    return layout_tags({}, Path("track.flac"))


def layout_tags(tags: dict[str, Any], source_path: Path) -> dict[str, Any]:
    """The tag dict handed to the layout template for a track tagged `tags` whose audio is the
    file at `source_path` (its stem stands in for a missing title, its extension is `ext`), so
    the importer's Accept and the Library's edits always agree on where a track goes.
    `album_comment` is the Release's disambiguation comment (unless the album name already has
    it in brackets, as streaming releases' names often do), `disc_of_many` the disc number on an
    album of more than one disc (by its disc total: without one, a track is on a single disc);
    each is empty when there's none, which an optional `[ … ]` part tells. The album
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
    disc = tags.get("disc") or 1
    album = tags.get("album") or "Unknown Album"
    comment = (tags.get("album_comment") or "").strip()
    if f"({comment.casefold()})" in album.casefold():
        comment = ""  # "From Zero (deluxe edition)" already names its "deluxe edition"
    return {
        "album_artist": album_artist or "Unknown Artist",
        "artist": tags.get("artist") or tags.get("album_artist") or "Unknown Artist",
        "album": album,
        "album_comment": comment,
        "track": tags.get("track") or 0,
        "disc": disc,
        "disc_of_many": disc if (tags.get("disc_total") or 0) > 1 else "",
        "year": tags.get("year") or 0,
        "title": tags.get("title") or source_path.stem,
        "ext": source_path.suffix.lstrip(".").lower(),
    }
