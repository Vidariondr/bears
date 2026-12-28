import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import bears
from bears.config import Settings, SettingsRefused, enforce_environment
from bears.core.version import VERSION
from bears.main import app
from bears.startup_check import write_problem


@pytest.fixture
def folders(tmp_path):
    for name in ("state", "import", "library", "downloads"):
        (tmp_path / name).mkdir()
    return Settings(
        db_path=tmp_path / "state" / "bears.db",
        import_dir=tmp_path / "import",
        library_dir=tmp_path / "library",
        downloads_dir=tmp_path / "downloads",
    )


def test_all_writable_passes(folders):
    assert write_problem(folders) is None


def test_unwritable_state_folder_names_owner_uid_and_chown_fix(folders):
    folders.state_dir.chmod(0o555)
    uid, gid = os.getuid(), os.getgid()

    message = write_problem(folders)

    assert message is not None
    assert "\n" not in message
    assert f"can't write to {folders.state_dir} " in message
    assert f"owned by uid {uid}, gid {gid}" in message
    assert f"Bears runs as uid {uid}, gid {gid}" in message
    assert message.endswith(
        f"docker compose run --rm --no-deps --user 0 bears chown -R {uid}:{gid} {folders.state_dir}"
    )


@pytest.mark.parametrize("field", ["import_dir", "library_dir", "downloads_dir"])
def test_unwritable_music_folder_suggests_matching_puid_never_chown(folders, field):
    folder = getattr(folders, field)
    folder.chmod(0o555)
    uid, gid = os.getuid(), os.getgid()

    message = write_problem(folders)

    assert message is not None
    assert "\n" not in message
    assert f"can't write to {folder} " in message
    assert f"owned by uid {uid}, gid {gid}" in message
    assert f"Bears runs as uid {uid}, gid {gid}" in message
    assert "chown" not in message
    assert f'user: "{uid}:{gid}"' in message


def test_existing_writable_db_passes(folders):
    folders.db_path.write_bytes(b"")
    assert write_problem(folders) is None


@pytest.mark.parametrize("suffix", ["", "-wal", "-shm", "-journal"])
def test_unwritable_db_or_sidecar_is_named_and_fix_covers_state_folder(folders, suffix):
    stuck = folders.db_path.with_name(folders.db_path.name + suffix)
    folders.db_path.write_bytes(b"")
    stuck.write_bytes(b"")
    stuck.chmod(0o444)
    uid, gid = os.getuid(), os.getgid()

    message = write_problem(folders)

    assert message is not None
    assert f"can't write to {stuck} " in message
    assert message.endswith(f"-R {uid}:{gid} {folders.state_dir}")


def test_missing_folder_is_reported(folders):
    folders.library_dir.rmdir()

    message = write_problem(folders)

    assert message is not None
    assert f"{folders.library_dir} doesn't exist" in message
    assert "chown" not in message


@pytest.mark.skipif(os.getuid() == 0, reason="root can write anywhere")
def test_root_owned_music_folder_never_suggests_running_as_root(folders):
    root_owned = Settings(
        db_path=folders.db_path, import_dir=Path("/"), library_dir=folders.library_dir
    )

    message = write_problem(root_owned)

    assert message is not None
    assert 'user: "0:' not in message
    assert "owned by root" in message


def test_with_the_downloader_off_its_downloads_folder_isnt_needed(folders):
    folders.downloads_dir.rmdir()
    folders.module_downloader_enabled = False

    assert write_problem(folders) is None


def _startup_check(env: dict[str, str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "bears.startup_check"],
        env={"PATH": os.environ["PATH"], **env},
        cwd=cwd,
        capture_output=True,
        text=True,
    )


def test_the_startup_check_refuses_a_missing_required_setting_before_migrations(folders, tmp_path):
    env = {
        "PYTHONPATH": str(Path(bears.__file__).resolve().parents[1]),
        "BEARS_DB_PATH": str(folders.db_path),
        "BEARS_IMPORT_DIR": str(folders.import_dir),
        "BEARS_LIBRARY_DIR": str(folders.library_dir),
        "BEARS_DOWNLOADS_DIR": str(folders.downloads_dir),
        "BEARS_NAVIDROME_URL": "http://navidrome:4533",
    }

    refused = _startup_check(env, tmp_path)
    configured = _startup_check(
        {**env, "BEARS_NAVIDROME_USERNAME": "bob", "BEARS_NAVIDROME_PASSWORD": "pw"}, tmp_path
    )

    assert refused.returncode == 1
    assert "BEARS_NAVIDROME_USERNAME, BEARS_NAVIDROME_PASSWORD" in refused.stderr
    assert (configured.returncode, configured.stderr) == (0, "")


def test_the_app_refuses_to_start_on_a_refusal():
    # The suite's settings have no Navidrome, as an install that never set it.
    with pytest.raises(SettingsRefused, match="BEARS_NAVIDROME_URL"), TestClient(app):
        pass


def test_an_unknown_setting_is_logged_and_bears_starts(folders, monkeypatch, caplog):
    folders.navidrome_url = "http://navidrome:4533"
    folders.navidrome_username = "bob"
    folders.navidrome_password = "pw"
    monkeypatch.setenv("BEARS_NAVIDROME_PASWORD", "typo")
    # A migration test run in this process before (Alembic's fileConfig) disables every logger
    # that existed then; the app's own process never runs one.
    monkeypatch.setattr(logging.getLogger("bears.config"), "disabled", False)

    with caplog.at_level(logging.WARNING, logger="bears"):
        enforce_environment(folders)

    assert "BEARS_NAVIDROME_PASWORD" in caplog.text
    assert "BEARS_NAVIDROME_PASSWORD?" in caplog.text


def test_the_app_logs_its_version_first(monkeypatch, caplog):
    monkeypatch.setattr(logging.getLogger("bears.main"), "disabled", False)  # see above

    with (
        caplog.at_level(logging.INFO, logger="bears"),
        pytest.raises(SettingsRefused),
        TestClient(app),
    ):
        pass

    assert caplog.records[0].getMessage() == f"Bears {VERSION}"
