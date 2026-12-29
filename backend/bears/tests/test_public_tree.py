"""What the public repo holds (launch 14–15; going-public 03): the maintainer's private repo is
cloned into a gitignored `private/` and this repo's checks never touch it, the manual test
environment isn't in the tree, and `.gitignore` keeps private files from being committed by
accident."""

import hashlib
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]

pytestmark = pytest.mark.docs

# Run from a git hook, git exports GIT_INDEX_FILE (and GIT_DIR...) pointing at the commit being
# made; drop them, and the user's config, so git sees the repo (or scratch repo) it's pointed at.
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
}

# Written split, so this file doesn't name them itself.
PRIVATE_WORDS = ("manual" + "-env", "manual" + "_env", "glue" + "tun")


def _git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args], cwd=cwd, env=ENV, capture_output=True, text=True, check=False
    )


def _ignored(tmp_path: Path, path: str) -> bool:
    """Whether this repo's `.gitignore` alone (not the user's own excludes) ignores `path`."""
    shutil.copy(REPO / ".gitignore", tmp_path / ".gitignore")
    _git(tmp_path, "init", "-q")
    args = ("-c", "core.excludesFile=/dev/null", "check-ignore", "-q", "--no-index", path)
    return _git(tmp_path, *args).returncode == 0


def test_pytest_ruff_and_docker_leave_private_alone():
    config = tomllib.loads((REPO / "pyproject.toml").read_text())
    pytest_config = config["tool"]["pytest"]["ini_options"]
    assert all(path.startswith("backend/") for path in pytest_config["testpaths"])
    assert "private" in pytest_config["norecursedirs"]
    assert "private" in config["tool"]["ruff"]["extend-exclude"]
    # The build context is only what the Dockerfile copies: private/ and local data never go in.
    dockerignore = (REPO / ".dockerignore").read_text().splitlines()
    assert dockerignore[dockerignore.index("*") + 1 :]  # everything out, then a few back in
    assert not [line for line in dockerignore if line.startswith("!") and "private" in line]


def test_the_tree_never_names_the_manual_test_environment():
    """Only `.gitignore`'s pattern for VPN configs may name it (and `.scratch/`, local scratch
    space that is never committed since the cut)."""
    words = "|".join(PRIVATE_WORDS)
    found = _git(REPO, "grep", "-l", "-i", "-E", words, "--", ":!.scratch", ":!.gitignore")

    assert found.stdout.splitlines() == []


@pytest.mark.parametrize(
    "path",
    [
        ".env",
        ".env.local",
        PRIVATE_WORDS[2] + ".yaml",
        PRIVATE_WORDS[2] + "/config.toml",
        "home.ovpn",
        "wg0.conf",
        ".claude/settings.local.json",
        ".claude/worktrees/agent-1/README.md",
        ".claude/scheduled_tasks.json",
        "song.mp3",
        "music/Artist/01 - Song.flac",
        "frontend/public/a.opus",
        "rip/track.wav",
        "rip/track.aiff",
        "rip/track.wv",
        "rip/track.ape",
        "rip/track.wma",
        "rip/track.aac",
        "private/README.md",
        ".scratch/notes/issues/01-x.md",
    ],
)
def test_gitignore_keeps_private_files_out(tmp_path, path):
    assert _ignored(tmp_path, path)


@pytest.mark.parametrize(
    "path",
    [
        ".env.example",
        "backend/bears/tests/fixtures/audio/silent.mp3",
        "backend/bears/tests/fixtures/audio/silent.flac",
        "backend/bears/tests/fixtures/audio/silent.wav",
        "backend/bears/tests/fixtures/audio/silent.aiff",
        ".claude/skills/issues/SKILL.md",
    ],
)
def test_gitignore_lets_the_repos_own_files_in(tmp_path, path):
    assert not _ignored(tmp_path, path)


# gnu.org's agpl-3.0.txt, byte for byte: GitHub detects the license only from the verbatim text.
AGPL_3_0_SHA256 = "0d96a4ff68ad6d4b6f1f30f713b18d5184912ba8dd389f86aa7710db079abcb0"


def test_license_is_the_verbatim_agpl_and_the_copyright_line_is_in_the_readme():
    assert hashlib.sha256((REPO / "LICENSE").read_bytes()).hexdigest() == AGPL_3_0_SHA256
    assert "Copyright (C) 2026 The Bears contributors" in (REPO / "README.md").read_text()
