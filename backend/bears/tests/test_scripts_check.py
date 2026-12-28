"""scripts/check: the repo's checks in parts, and `--staged`, which picks the parts a commit
needs (what .githooks/pre-commit runs). Run against a scratch git repo with `--dry-run`, which
prints the parts instead of running them."""

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check"


# Run from a git hook, git exports GIT_INDEX_FILE (and GIT_DIR...) pointing at the commit being
# made; drop them so git here sees the scratch repo.
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {"BEARS_DEV_SHELL": "1"}


def _run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(SCRIPT), *args], cwd=cwd, env=ENV, capture_output=True, text=True)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    return tmp_path


def _stage(repo: Path, *paths: str) -> None:
    for path in paths:
        file = repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("x\n")
    _git(repo, "add", *paths)


def _parts(repo: Path) -> list[str]:
    result = _run(repo, "--staged", "--dry-run")
    assert result.returncode == 0, result.stderr
    return result.stdout.split()


def test_docs_only_commit_runs_the_docs_part(repo: Path) -> None:
    _stage(repo, "README.md", ".scratch/x/issue.txt", "docs/notes.txt")
    assert _parts(repo) == ["docs"]


def test_app_code_runs_every_part(repo: Path) -> None:
    _stage(repo, "README.md", "backend/bears/app.py")
    assert _parts(repo) == ["fast", "pytest", "smoke"]


def test_markdown_inside_the_app_is_not_docs(repo: Path) -> None:
    _stage(repo, "frontend/NOTES.md")
    assert _parts(repo) == ["fast", "pytest", "smoke"]


def test_non_app_files_skip_the_smoke_check(repo: Path) -> None:
    _stage(repo, "flake.nix", "backend/bears/tests/manual_env/env.py")
    assert _parts(repo) == ["fast", "pytest"]


def test_empty_commit_runs_the_full_set(repo: Path) -> None:
    assert _parts(repo) == ["fast", "pytest"]


def test_unknown_part_is_refused(repo: Path) -> None:
    result = _run(repo, "lint")
    assert result.returncode == 2
    assert "fast|pytest|smoke|docs|all" in result.stderr
