"""What Accept left in the set-aside area (Bears' state folder), for tests that check a library
file it replaced or removed was kept, not lost."""

from bears.core.library_edits import set_aside


def set_aside_files() -> dict[str, bytes]:
    """Every file in the set-aside area, by name, with its bytes."""
    root = set_aside.area()
    if not root.is_dir():
        return {}
    return {p.name: p.read_bytes() for p in root.rglob("*") if p.is_file()}
