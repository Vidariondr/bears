"""The maintainer's private repo, cloned into a gitignored `private/` (launch issue 14): this
repo's checks never touch it, and `scripts/manual-env` hands over to its copy."""

import os
import shutil
import stat
import subprocess
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SHIM = REPO / "scripts" / "manual-env"

# Run from a git hook, git exports GIT_INDEX_FILE (and GIT_DIR...) pointing at the commit being
# made; drop them, and the user's config (signing), so git here sees the scratch repo.
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.com",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.com",
}


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True)


def test_pytest_ruff_git_and_docker_leave_private_alone():
    config = tomllib.loads((REPO / "pyproject.toml").read_text())
    pytest_config = config["tool"]["pytest"]["ini_options"]
    assert all(path.startswith("backend/") for path in pytest_config["testpaths"])
    assert "private" in pytest_config["norecursedirs"]
    assert "private" in config["tool"]["ruff"]["extend-exclude"]
    assert "/private/" in (REPO / ".gitignore").read_text().splitlines()
    assert "private" in (REPO / ".dockerignore").read_text().splitlines()


def _checkout(tmp_path: Path) -> Path:
    """A scratch main checkout holding a copy of scripts/manual-env, committed."""
    main = tmp_path / "bears"
    (main / "scripts").mkdir(parents=True)
    shutil.copy(SHIM, main / "scripts" / "manual-env")
    _git(main, "init", "-q", "-b", "main")
    _git(main, "add", ".")
    _git(main, "commit", "-q", "-m", "scripts")
    return main


def _fake_private(main: Path) -> None:
    script = main / "private" / "scripts" / "manual-env"
    script.parent.mkdir(parents=True)
    script.write_text('#!/bin/sh\necho "checkout=$BEARS_DEV_MANUAL_CHECKOUT args=$*"\n')
    script.chmod(script.stat().st_mode | stat.S_IXUSR)


def test_manual_env_runs_the_main_checkouts_private_copy_on_this_checkout(tmp_path):
    main = _checkout(tmp_path)
    _fake_private(main)
    worktree = tmp_path / "worktree"
    _git(main, "worktree", "add", "-q", "--detach", str(worktree))

    from_main = subprocess.run(
        [str(main / "scripts" / "manual-env"), "up"], env=ENV, capture_output=True, text=True
    )
    from_worktree = subprocess.run(
        [str(worktree / "scripts" / "manual-env"), "pending", "Crazy"],
        env=ENV,
        capture_output=True,
        text=True,
    )

    assert from_main.stdout == f"checkout={main.resolve()} args=up\n"
    assert from_worktree.stdout == f"checkout={worktree.resolve()} args=pending Crazy\n"


def test_manual_env_without_the_private_repo_says_where_it_goes(tmp_path):
    main = _checkout(tmp_path)

    result = subprocess.run(
        [str(main / "scripts" / "manual-env"), "up"], env=ENV, capture_output=True, text=True
    )

    assert result.returncode == 1
    assert f"{main.resolve()}/private" in result.stderr
