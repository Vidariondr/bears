"""Renders a library file path from a user-configurable template (see
`settings_store.DEFAULTS["library.layout_template"]`) and a tag dict. Sanitization here is
load-bearing, not cosmetic: tag values can come from external metadata APIs, and get
interpolated directly into a filesystem path, so a crafted value must not be able to escape
`library_dir`."""

import re
from pathlib import Path
from typing import Any

_UNSAFE_CHARS = re.compile(r"[\\/\x00]")


def sanitize_component(value: str) -> str:
    value = _UNSAFE_CHARS.sub("_", value)
    value = value.strip().strip(".")
    return value or "_"


def render_library_path(library_dir: Path, template: str, tags: dict[str, Any]) -> Path:
    safe_tags = {
        key: sanitize_component(value) if isinstance(value, str) else value
        for key, value in tags.items()
    }
    rendered = template.format(**safe_tags)

    library_dir_resolved = library_dir.resolve()
    resolved = (library_dir_resolved / rendered).resolve()
    if not resolved.is_relative_to(library_dir_resolved):
        raise ValueError(f"rendered library path {resolved} escapes library_dir {library_dir_resolved}")
    return resolved
