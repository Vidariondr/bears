import errno
import os
from pathlib import Path

import pytest

from bears.core.files import atomic_move


def test_atomic_move_same_filesystem(tmp_path: Path) -> None:
    src = tmp_path / "src.txt"
    src.write_bytes(b"hello")
    dst = tmp_path / "nested" / "dst.txt"

    atomic_move(src, dst)

    assert not src.exists()
    assert dst.read_bytes() == b"hello"


def test_atomic_move_falls_back_across_devices(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = tmp_path / "src.txt"
    src.write_bytes(b"cross-device payload")
    dst = tmp_path / "nested" / "dst.txt"

    real_replace = os.replace
    calls = {"count": 0}

    def fake_replace(a, b):
        calls["count"] += 1
        if calls["count"] == 1:
            raise OSError(errno.EXDEV, "Invalid cross-device link")
        return real_replace(a, b)

    monkeypatch.setattr(os, "replace", fake_replace)

    atomic_move(src, dst)

    assert not src.exists()
    assert dst.read_bytes() == b"cross-device payload"
    # the fallback's final rename onto dst's filesystem also goes through os.replace
    assert calls["count"] == 2


def test_atomic_move_reraises_other_oserrors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = tmp_path / "src.txt"
    src.write_bytes(b"data")
    dst = tmp_path / "dst.txt"

    def fake_replace(a, b):
        raise OSError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(os, "replace", fake_replace)

    with pytest.raises(OSError):
        atomic_move(src, dst)

    assert src.exists()  # source must survive an unrelated failure
