import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import bears
from bears import startup_check
from bears.config import Settings, SettingsRefused, enforce_environment
from bears.core.version import VERSION
from bears.main import app
from bears.startup_check import mount_points, mount_problem, write_problem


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
    folders.disabled_modules = "downloader"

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


# --- The image's mount check (`--require-mounts`) -------------------------------------------------

# /proc/self/mountinfo lines: field 5 is the mount point. The container's root, then the usual
# mounts that hold none of Bears' folders.
_ROOT = "410 300 0:38 / / rw,relatime - overlay overlay rw"
_OTHERS = [
    "411 410 0:40 / /proc rw,nosuid - proc proc rw",
    "412 410 0:41 / /dev rw,nosuid - tmpfs tmpfs rw",
    "413 410 0:38 /srv/bears/state /app/state rw,noatime - btrfs /dev/sda1 rw",
]


def _bind(host: str, point: str) -> str:
    return f"420 410 0:38 {host} {point} rw,noatime - btrfs /dev/sda1 rw"


def _volume(name: str, point: str) -> str:
    return _bind(f"/var/lib/docker/volumes/{name}/_data", point)


def _mountinfo(*lines: str) -> str:
    return "\n".join([_ROOT, *_OTHERS, *lines]) + "\n"


_IMAGE = Settings(
    import_dir=Path("/data/import"),
    library_dir=Path("/data/library"),
    downloads_dir=Path("/data/downloads"),
)
_ALL_BOUND = [
    _bind("/srv/import", "/data/import"),
    _bind("/srv/music", "/data/library"),
    _bind("/srv/slskd", "/data/downloads"),
]


def test_three_bind_mounts_pass():
    assert mount_problem(_IMAGE, _mountinfo(*_ALL_BOUND)) is None


@pytest.mark.parametrize(
    ("point", "what"),
    [
        ("/data/import", "your import folder"),
        ("/data/library", "Navidrome's music folder"),
        ("/data/downloads", "slskd's downloads folder"),
    ],
)
def test_a_folder_under_only_the_containers_root_is_refused_naming_the_mount(point, what):
    others = [line for line in _ALL_BOUND if line.split(" ")[4] != point]

    message = mount_problem(_IMAGE, _mountinfo(*others))

    assert message == (
        f"Bears can't start: {point} isn't mounted from the host, so what Bears writes there "
        f"would stay inside the container. Fix: mount {what} there in docker-compose.yml "
        f"(volumes: - /your/folder:{point})"
    )


def test_named_volumes_pass():
    lines = [_volume("music", "/data/library"), _volume("bears_import", "/data/import"),
             _volume("slskd", "/data/downloads")]  # fmt: skip
    assert mount_problem(_IMAGE, _mountinfo(*lines)) is None


def test_one_mount_on_a_parent_folder_holds_all_three():
    assert mount_problem(_IMAGE, _mountinfo(_bind("/srv/bears", "/data"))) is None


def test_a_mount_next_to_a_folder_doesnt_hold_it():
    # /data/library-old is no parent of /data/library.
    lines = [*_ALL_BOUND[0::2], _bind("/srv/old", "/data/library-old")]
    assert "/data/library isn't mounted" in (mount_problem(_IMAGE, _mountinfo(*lines)) or "")


def test_an_escaped_space_in_a_mount_point_is_decoded():
    config = Settings(
        import_dir=Path("/data/import"),
        library_dir=Path("/data/my music"),
        downloads_dir=Path("/data/downloads"),
    )
    lines = [*_ALL_BOUND[0::2], _bind("/srv/music", "/data/my\\040music")]

    assert mount_points(_mountinfo(*lines))[-1] == Path("/data/my music")
    assert mount_problem(config, _mountinfo(*lines)) is None


def test_an_unmounted_downloads_folder_passes_with_the_downloader_off():
    config = _IMAGE.model_copy(update={"disabled_modules": "downloader"})
    assert mount_problem(config, _mountinfo(*_ALL_BOUND[:2])) is None


def test_only_the_entrypoints_flag_runs_the_mount_check(folders, monkeypatch, tmp_path, capsys):
    folders.navidrome_url = "http://navidrome:4533"
    folders.navidrome_username = "bob"
    folders.navidrome_password = "pw"
    monkeypatch.setattr(startup_check, "settings", folders)
    only_root = tmp_path / "mountinfo"
    only_root.write_text(_mountinfo())
    monkeypatch.setattr(startup_check, "_MOUNTINFO", only_root)

    monkeypatch.setattr(sys, "argv", ["startup_check"])
    startup_check.main()  # no exit: the mount table isn't read
    monkeypatch.setattr(sys, "argv", ["startup_check", "--require-mounts"])
    with pytest.raises(SystemExit) as exited:
        startup_check.main()

    assert exited.value.code == 1
    assert f"{folders.import_dir} isn't mounted from the host" in capsys.readouterr().err


def test_a_symlink_into_a_mounted_folder_counts_as_mounted(tmp_path):
    music = tmp_path / "mnt" / "music"
    music.mkdir(parents=True)
    link = tmp_path / "library"
    link.symlink_to(music)
    config = _IMAGE.model_copy(update={"library_dir": link})
    lines = [*_ALL_BOUND[0::2], _bind("/srv/music", str(music))]

    assert mount_problem(config, _mountinfo(*lines)) is None


# --- Which modules need which folder (#43) --------------------------------------------------------

# The import folder is needed while the Importer or the Downloader (which hands finished files to
# it) is on; the library folder always, since the Library scan runs whatever modules are on.
_IMPORT_NEEDED = ["", "importer", "downloader"]
_EVERY_MODULE = "discovery,downloader,importer,library,audio_editor"


def _missing_message(path: Path) -> str:
    return (
        f"Bears can't start: {path} doesn't exist. "
        "Fix: create it, or mount it in docker-compose.yml"
    )


@pytest.mark.parametrize("disabled", _IMPORT_NEEDED)
def test_a_missing_import_folder_refuses_while_the_importer_or_downloader_is_on(folders, disabled):
    folders.import_dir.rmdir()
    folders.disabled_modules = disabled

    assert write_problem(folders) == _missing_message(folders.import_dir)


@pytest.mark.parametrize("disabled", _IMPORT_NEEDED)
def test_an_unwritable_import_folder_refuses_while_the_importer_or_downloader_is_on(
    folders, disabled
):
    folders.import_dir.chmod(0o555)
    folders.disabled_modules = disabled

    assert f"can't write to {folders.import_dir} " in (write_problem(folders) or "")


@pytest.mark.parametrize("disabled", _IMPORT_NEEDED)
def test_an_unmounted_import_folder_refuses_while_the_importer_or_downloader_is_on(disabled):
    config = _IMAGE.model_copy(update={"disabled_modules": disabled})

    message = mount_problem(config, _mountinfo(*_ALL_BOUND[1:]))

    assert message is not None
    assert message.startswith("Bears can't start: /data/import isn't mounted from the host")


@pytest.mark.parametrize("state", ["missing", "unwritable"])
def test_with_the_importer_and_downloader_off_the_import_folder_isnt_written(folders, state):
    if state == "missing":
        folders.import_dir.rmdir()
    else:
        folders.import_dir.chmod(0o555)
    folders.disabled_modules = "importer,downloader"

    assert write_problem(folders) is None


def test_with_the_importer_and_downloader_off_the_library_and_state_are_still_written(folders):
    folders.import_dir.rmdir()
    folders.disabled_modules = "importer,downloader"
    folders.library_dir.chmod(0o555)
    assert f"can't write to {folders.library_dir} " in (write_problem(folders) or "")

    folders.library_dir.chmod(0o755)
    folders.state_dir.chmod(0o555)
    assert f"can't write to {folders.state_dir} " in (write_problem(folders) or "")


def test_with_the_importer_and_downloader_off_an_unmounted_import_folder_passes():
    config = _IMAGE.model_copy(update={"disabled_modules": "importer,downloader"})
    library_only = [_bind("/srv/music", "/data/library")]

    assert mount_problem(config, _mountinfo(*library_only)) is None
    assert "/data/library isn't mounted" in (mount_problem(config, _mountinfo()) or "")


def test_with_every_module_off_the_library_folder_is_still_required(folders):
    folders.disabled_modules = _EVERY_MODULE
    config = _IMAGE.model_copy(update={"disabled_modules": _EVERY_MODULE})
    assert "/data/library isn't mounted" in (mount_problem(config, _mountinfo()) or "")

    folders.library_dir.chmod(0o555)
    assert f"can't write to {folders.library_dir} " in (write_problem(folders) or "")

    folders.library_dir.chmod(0o755)
    folders.library_dir.rmdir()
    assert write_problem(folders) == _missing_message(folders.library_dir)
