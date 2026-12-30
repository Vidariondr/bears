"""scripts/ci/: the shell steps of .github/workflows/ci.yml, run here against scratch git repos
(and, for the image steps, a fake `docker` on PATH)."""

import os
import subprocess
from pathlib import Path

import pytest

CI_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts" / "ci"

# Run from a git hook, git exports GIT_INDEX_FILE (and GIT_DIR...) pointing at the commit being
# made; drop them so git here sees the scratch repo. The user's own git config (commit signing)
# stays out too.
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")} | {
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.org",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.org",
}


def _run(cwd: Path, script: str, *args: str, env: dict[str, str] | None = None):
    return subprocess.run(
        [str(CI_SCRIPTS / script), *args],
        cwd=cwd,
        env=env or ENV,
        capture_output=True,
        text=True,
    )


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, env=ENV, check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, files: dict[str, str], message: str = "c") -> str:
    for path, text in files.items():
        file = repo / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    return tmp_path


# ---- check-release-tag ----

PYPROJECT = '[project]\nname = "bears"\nversion = "{}"\n\n[tool.x]\nversion = "9.9.9"\n'
CHANGELOG = "# Changelog\n\n## [{}] - 2027-01-05\n\n- Things.\n"


def _release(repo: Path, version: str = "0.2.0", changelog: str | None = None) -> None:
    _commit(
        repo,
        {
            "pyproject.toml": PYPROJECT.format(version),
            "CHANGELOG.md": CHANGELOG.format(version) if changelog is None else changelog,
        },
    )


def test_a_tag_on_main_matching_pyproject_with_a_changelog_section_passes(repo: Path) -> None:
    _release(repo)
    _git(repo, "tag", "v0.2.0")

    result = _run(repo, "check-release-tag", "v0.2.0", "main")

    assert result.returncode == 0, result.stderr


def test_a_tag_off_main_is_refused(repo: Path) -> None:
    _release(repo)
    _git(repo, "switch", "-q", "-c", "side")
    _commit(repo, {"x.txt": "x\n"})
    _git(repo, "tag", "v0.2.0")

    result = _run(repo, "check-release-tag", "v0.2.0", "main")

    assert result.returncode == 1
    assert "isn't on main" in result.stderr


def test_a_tag_not_matching_pyproject_is_refused(repo: Path) -> None:
    _release(repo, version="0.1.0", changelog=CHANGELOG.format("0.2.0"))
    _git(repo, "tag", "v0.2.0")

    result = _run(repo, "check-release-tag", "v0.2.0", "main")

    assert result.returncode == 1
    assert "pyproject.toml says 0.1.0" in result.stderr


def test_a_tag_without_a_changelog_section_is_refused(repo: Path) -> None:
    _release(repo, changelog="# Changelog\n\n## [0.2.1] - 2027-01-05\n\n## 0.1.0\n")
    _git(repo, "tag", "v0.2.0")

    result = _run(repo, "check-release-tag", "v0.2.0", "main")

    assert result.returncode == 1
    assert "CHANGELOG.md has no section for 0.2.0" in result.stderr


def test_an_unbracketed_changelog_heading_counts(repo: Path) -> None:
    _release(repo, changelog="## 0.2.0\n\n- Things.\n")
    _git(repo, "tag", "v0.2.0")

    assert _run(repo, "check-release-tag", "v0.2.0", "main").returncode == 0


def test_a_tag_that_isnt_vX_Y_Z_is_refused(repo: Path) -> None:
    _release(repo)
    _git(repo, "tag", "v0.2")

    result = _run(repo, "check-release-tag", "v0.2", "main")

    assert result.returncode == 1
    assert "vX.Y.Z" in result.stderr


# ---- check-commits ----

# A GitHub token gitleaks recognises, assembled here so this file itself holds no secret.
FAKE_TOKEN = "ghp" + "_" + "R8xK2mPq7Vn4Lw9Zt3Hy6Bc1Df5Gj0Ks8Ua2E"


def test_a_clean_range_passes(repo: Path) -> None:
    base = _commit(repo, {"a.txt": "a\n"})
    _commit(repo, {"b.txt": "b\n"})

    result = _run(repo, "check-commits", base)

    assert result.returncode == 0, result.stdout + result.stderr


def test_trailing_whitespace_in_the_range_fails(repo: Path) -> None:
    base = _commit(repo, {"a.txt": "a\n"})
    _commit(repo, {"b.txt": "b   \n"})

    result = _run(repo, "check-commits", base)

    assert result.returncode != 0
    assert "b.txt" in result.stdout


def test_a_secret_in_any_commit_of_the_range_fails(repo: Path) -> None:
    base = _commit(repo, {"a.txt": "a\n"})
    _commit(repo, {"config.py": f'TOKEN = "{FAKE_TOKEN}"\n'})
    _commit(repo, {"config.py": "TOKEN = None\n"})  # removed again: still in history

    result = _run(repo, "check-commits", base)

    assert result.returncode != 0
    assert "RuleID:      github-pat" in result.stdout
    assert FAKE_TOKEN not in result.stdout + result.stderr  # redacted in the CI log


def test_a_secret_before_the_range_is_not_its_business(repo: Path) -> None:
    _commit(repo, {"config.py": f'TOKEN = "{FAKE_TOKEN}"\n'})
    base = _commit(repo, {"config.py": "TOKEN = None\n"})
    _commit(repo, {"b.txt": "b\n"})

    assert _run(repo, "check-commits", base).returncode == 0


def test_a_new_branch_push_checks_the_last_commit(repo: Path) -> None:
    # GitHub sends `before` as forty zeros when the pushed ref is new.
    _commit(repo, {"a.txt": "a   \n"})
    _commit(repo, {"b.txt": "b\n"})

    assert _run(repo, "check-commits", "0" * 40).returncode == 0
    _commit(repo, {"c.txt": "c   \n"})
    assert _run(repo, "check-commits", "0" * 40).returncode != 0


# ---- image-boot-check (against a fake docker that reports the given health states) ----

FAKE_DOCKER = """#!/usr/bin/env bash
case "$1" in
  run) echo container-id ;;
  inspect) state=$(head -n 1 "$STATES"); [ "$(wc -l < "$STATES")" -gt 1 ] && sed -i 1d "$STATES"
           echo "$state" ;;
  logs) echo "the container's log" ;;
esac
"""


def _boot_check(tmp_path: Path, *states: str):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(FAKE_DOCKER)
    (bin_dir / "docker").chmod(0o755)
    (tmp_path / "states").write_text("".join(f"{s}\n" for s in states))
    env = ENV | {"PATH": f"{bin_dir}:{ENV['PATH']}", "STATES": str(tmp_path / "states")}
    return _run(tmp_path, "image-boot-check", "bears:test", "5", env=env)


def test_an_image_that_turns_healthy_passes(tmp_path: Path) -> None:
    result = _boot_check(tmp_path, "running starting", "running starting", "running healthy")

    assert result.returncode == 0, result.stderr


def test_an_unhealthy_image_fails_with_its_log(tmp_path: Path) -> None:
    result = _boot_check(tmp_path, "running starting", "running unhealthy")

    assert result.returncode == 1
    assert "reported unhealthy" in result.stderr
    assert "the container's log" in result.stderr


def test_an_image_that_exits_fails(tmp_path: Path) -> None:
    result = _boot_check(tmp_path, "exited ")

    assert result.returncode == 1
    assert "stopped (exited)" in result.stderr


# ---- check-same-image ----

# `docker buildx imagetools inspect --raw` of a pushed index: the image's manifest and its
# attestation's (as the CI run of 31d4ab3 pushed them).
PUSHED_INDEX = """{
  "mediaType": "application/vnd.oci.image.index.v1+json",
  "manifests": [
    {"digest": "sha256:aaa", "platform": {"architecture": "amd64", "os": "linux"}},
    {"digest": "sha256:att", "platform": {"architecture": "unknown", "os": "unknown"},
     "annotations": {"vnd.docker.reference.type": "attestation-manifest"}}
  ]
}"""


def _same_image(tmp_path: Path, checked: str):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "docker").write_text(f"#!/usr/bin/env bash\ncat <<'JSON'\n{PUSHED_INDEX}\nJSON\n")
    (bin_dir / "docker").chmod(0o755)
    env = ENV | {"PATH": f"{bin_dir}:{ENV['PATH']}"}
    return _run(tmp_path, "check-same-image", checked, "ghcr.io/o/bears@sha256:idx", env=env)


def test_the_boot_checked_image_pushed_passes(tmp_path: Path) -> None:
    result = _same_image(tmp_path, "sha256:aaa")

    assert result.returncode == 0, result.stderr


def test_a_rebuilt_image_is_refused(tmp_path: Path) -> None:
    result = _same_image(tmp_path, "sha256:bbb")

    assert result.returncode == 1
    assert "isn't the boot-checked one" in result.stderr
