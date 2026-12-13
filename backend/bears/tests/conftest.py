import shutil
from pathlib import Path

import pytest

AUDIO_FIXTURES = Path(__file__).parent / "fixtures" / "audio"


@pytest.fixture
def audio_file(tmp_path):
    """Copy a committed silent audio fixture (by extension, e.g. "mp3") to a fresh path."""

    def _make(ext: str, dest: Path | None = None) -> Path:
        dest = dest or tmp_path / f"track.{ext}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(AUDIO_FIXTURES / f"silent.{ext}", dest)
        return dest

    return _make
