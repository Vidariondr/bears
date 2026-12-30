"""scripts/check-uv-build, which says what to change when the dev shell's uv leaves pyproject.toml's
uv_build range (uv would download a uv-build binary that can't run on NixOS)."""

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check-uv-build"


def _check(tmp_path: Path, requires: str, uv: str) -> subprocess.CompletedProcess[str]:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(f'[build-system]\nrequires = ["{requires}"]\nbuild-backend = "uv_build"\n')
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(pyproject), uv], capture_output=True, text=True
    )


@pytest.mark.parametrize("uv", ["0.14.0", "0.14.9"])
def test_a_uv_inside_the_range_passes(tmp_path, uv):
    assert _check(tmp_path, "uv_build>=0.14.0,<0.15", uv).returncode == 0


@pytest.mark.parametrize("uv", ["0.15.0", "0.13.9"])
def test_a_uv_outside_the_range_says_what_to_change(tmp_path, uv):
    result = _check(tmp_path, "uv_build>=0.14.0,<0.15", uv)

    assert result.returncode == 1
    minor = int(uv.split(".")[1])
    assert f'requires = ["uv_build>=0.{minor}.0,<0.{minor + 1}"]' in result.stderr


def test_the_repos_own_range_fits_the_dev_shells_uv():
    result = subprocess.run([sys.executable, str(SCRIPT)], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
