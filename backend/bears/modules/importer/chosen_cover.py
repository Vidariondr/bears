"""Where Chosen covers wait for Accept: one image per Incoming track in Bears' data folder
(`<state_dir>/chosen-covers/<pending id>.jpg|png`), already checked to be a JPEG or PNG. The
row's `chosen_cover_source` says where it came from; the file is the image itself."""

from pathlib import Path

from bears.config import settings
from bears.core.covers import CoverImage, UnsupportedImageError
from bears.core.files import atomic_write_bytes

_DIR_NAME = "chosen-covers"


def _dir() -> Path:
    return settings.state_dir / _DIR_NAME


def _stored(pending_id: str) -> list[Path]:
    folder = _dir()
    if not folder.is_dir():
        return []
    return [path for path in folder.glob(f"{pending_id}.*") if path.suffix in (".jpg", ".png")]


def store(pending_id: str, image: CoverImage) -> None:
    """Keep `image` as the track's Chosen cover, replacing any earlier one."""
    path = _dir() / f"{pending_id}.{image.ext}"
    atomic_write_bytes(path, image.data)
    for other in _stored(pending_id):
        if other != path:
            other.unlink(missing_ok=True)


def load(pending_id: str) -> CoverImage | None:
    """The track's Chosen cover, or None when it has none (or the stored file went bad)."""
    for path in _stored(pending_id):
        try:
            return CoverImage.from_bytes(path.read_bytes())
        except (OSError, UnsupportedImageError):
            continue
    return None


def exists(pending_id: str) -> bool:
    return bool(_stored(pending_id))


def remove(pending_id: str) -> None:
    for path in _stored(pending_id):
        path.unlink(missing_ok=True)


def stored_ids() -> set[str]:
    """Every Incoming track that has a Chosen cover stored."""
    folder = _dir()
    if not folder.is_dir():
        return set()
    return {path.stem for path in folder.iterdir() if path.suffix in (".jpg", ".png")}
