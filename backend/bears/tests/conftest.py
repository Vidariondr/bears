import shutil
import subprocess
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


@pytest.fixture
def tone_file(tmp_path):
    """Generate a 3-second sine tone with ffmpeg (by extension, e.g. "flac") at `volume` (linear,
    1.0 = the sine source's own level), for tests that need audio with real loudness."""

    def _make(ext: str, volume: float = 1.0, dest: Path | None = None) -> Path:
        dest = dest or tmp_path / f"tone.{ext}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [
                "ffmpeg", "-loglevel", "error", "-nostdin", "-y",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                "-af", f"volume={volume}", "-map_metadata", "-1", str(dest),
            ],
            check=True,
        )  # fmt: skip
        return dest

    return _make
