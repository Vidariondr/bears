import os
from pathlib import Path

import pytest

from bears.config import Settings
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
    assert f"PUID={uid} and PGID={gid}" in message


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
    assert "PUID=0" not in message
    assert "owned by root" in message


def test_with_the_downloader_off_its_downloads_folder_isnt_needed(folders):
    folders.downloads_dir.rmdir()
    folders.module_downloader_enabled = False

    assert write_problem(folders) is None
