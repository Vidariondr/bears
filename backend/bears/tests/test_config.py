"""Settings seam: every setting is read only under its BEARS_* name, and the start check
(`check_environment`) says what's missing, unknown or removed.

Every test builds `Settings` against a temporary `.env` and a cleaned environment, never the
developer's real `.env`."""

import re
import subprocess
from pathlib import Path

import pytest

from bears.config import (
    MODULE_OLD_NAMES,
    MODULES,
    REMOVED_NAMES,
    Settings,
    check_environment,
    environment_names,
    settings,
)

REQUIRED = {
    "BEARS_NAVIDROME_URL": "http://navidrome:4533",
    "BEARS_NAVIDROME_USERNAME": "bob",
    "BEARS_NAVIDROME_PASSWORD": "hunter2",
}


@pytest.fixture
def clean_env(monkeypatch):
    for name in ["NAVIDROME_USERNAME", "APP_CONTACT", "LIBRARY_DIR", *REQUIRED]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("BEARS_APP_CONTACT", raising=False)
    return monkeypatch


def settings_from(tmp_path, dotenv: str) -> Settings:
    path = tmp_path / ".env"
    path.write_text(dotenv)
    return Settings(_env_file=path)


def configured(**overrides) -> Settings:
    """Settings with the three required ones set, as a working install has them."""
    values = {name.removeprefix("BEARS_").lower(): value for name, value in REQUIRED.items()}
    return Settings(_env_file=None, **{**values, **overrides})


def test_a_setting_is_read_under_its_bears_name(tmp_path, clean_env):
    s = settings_from(tmp_path, "BEARS_APP_CONTACT=me@example.org\nBEARS_NAVIDROME_USERNAME=bob\n")

    assert s.app_contact == "me@example.org"
    assert s.navidrome_username == "bob"


def test_an_unprefixed_name_is_never_read(tmp_path, clean_env):
    clean_env.setenv("APP_CONTACT", "from-env")
    clean_env.setenv("LIBRARY_DIR", "/elsewhere")

    s = settings_from(tmp_path, "NAVIDROME_USERNAME=bob\n")

    assert s.app_contact == ""
    assert s.navidrome_username == ""
    assert str(s.library_dir) == "/data/library"


def test_the_navidrome_settings_have_no_defaults():
    s = Settings(_env_file=None)

    assert (s.navidrome_url, s.navidrome_username, s.navidrome_password) == ("", "", "")


def test_a_working_install_passes_the_check():
    check = check_environment([*REQUIRED, "BEARS_SLSKD_URL", "PATH", "HOME"], configured())

    assert check.refusals == []
    assert check.warnings == []


def test_missing_required_settings_refuse_start_naming_them():
    check = check_environment([], configured(navidrome_username="", navidrome_password=""))

    assert len(check.refusals) == 1
    assert "BEARS_NAVIDROME_USERNAME" in check.refusals[0]
    assert "BEARS_NAVIDROME_PASSWORD" in check.refusals[0]
    assert "BEARS_NAVIDROME_URL" not in check.refusals[0]


def test_an_unknown_bears_name_warns_with_the_closest_real_setting():
    check = check_environment(["BEARS_NAVIDROME_PASWORD"], configured())

    assert check.refusals == []
    assert len(check.warnings) == 1
    assert "BEARS_NAVIDROME_PASWORD" in check.warnings[0]
    assert "did you mean BEARS_NAVIDROME_PASSWORD?" in check.warnings[0]


def test_an_unknown_bears_name_with_nothing_near_warns_without_a_suggestion():
    check = check_environment(["BEARS_FAVOURITE_COLOUR"], configured())

    assert len(check.warnings) == 1
    assert "BEARS_FAVOURITE_COLOUR" in check.warnings[0]
    assert "did you mean" not in check.warnings[0]


def test_names_are_compared_ignoring_case_as_they_are_read():
    check = check_environment(["bears_slskd_url", "navidrome_password"], configured())

    assert check.warnings == []
    assert len(check.refusals) == 1
    assert "BEARS_NAVIDROME_PASSWORD" in check.refusals[0]


@pytest.mark.parametrize(
    "old,new",
    [
        ("NAVIDROME_USERNAME", "BEARS_NAVIDROME_USERNAME"),
        ("NAVIDROME_PASSWORD", "BEARS_NAVIDROME_PASSWORD"),
        ("APP_CONTACT", "BEARS_APP_CONTACT"),
        ("DISCOGS_TOKEN", "BEARS_DISCOGS_TOKEN"),
        ("SLSKD_API_KEY", "BEARS_SLSKD_API_KEY"),
        ("ACOUSTID_API_KEY", "BEARS_ACOUSTID_USER_KEY"),
        ("BEARS_ACOUSTID_API_KEY", "BEARS_ACOUSTID_USER_KEY"),
    ],
)
def test_a_removed_name_refuses_start_naming_its_replacement(old, new):
    check = check_environment([old], configured())

    assert len(check.refusals) == 1
    assert old in check.refusals[0]
    assert new in check.refusals[0]
    assert check.warnings == []


def test_every_removed_name_points_at_a_real_setting_or_says_what_replaces_it():
    known = {f"BEARS_{field.upper()}" for field in Settings.model_fields}
    for old, replacement in REMOVED_NAMES.items():
        assert old == old.upper()
        assert old not in known
        assert replacement.startswith("BEARS_")


def test_dev_names_are_skipped():
    check = check_environment(
        ["BEARS_DEV_SHELL", "BEARS_DEV_URL", "BEARS_DEV_ANYTHING"], configured()
    )

    assert check.refusals == []
    assert check.warnings == []


def test_the_check_reads_names_from_dotenv_too(tmp_path, clean_env):
    (tmp_path / ".env").write_text("APP_CONTACT=me@example.org\nBEARS_NAVIDROME_URLL=x\n")
    clean_env.chdir(tmp_path)

    names = environment_names()

    assert {"APP_CONTACT", "BEARS_NAVIDROME_URLL"} <= set(names)


REPO = Path(__file__).resolve().parents[3]


def _tracked(folder: str) -> list[str]:
    listed = subprocess.run(
        ["git", "ls-files", "-z", "--", folder],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    )
    return [name for name in listed.stdout.split("\0") if name]


def test_no_removed_name_is_left_in_code_compose_or_scripts():
    """Only the removed-names list (and its tests) still say an old name: nothing tells a user
    to set one, nor reads one."""
    unprefixed = [old for old in REMOVED_NAMES if not old.startswith("BEARS_")]
    old_name = re.compile(rf"(?<![A-Z_])({'|'.join(REMOVED_NAMES)})(?![A-Z_])")
    files = [
        REPO / ".env.example",
        *REPO.glob("docker-compose*.yml"),
        # Tracked files only: an ignored `__pycache__/*.pyc` isn't text.
        *(REPO / name for name in _tracked("scripts")),
        *(REPO / "backend" / "bears").rglob("*.py"),
        *(REPO / "frontend" / "src").rglob("*.ts*"),
    ]
    allowed = {REPO / "backend" / "bears" / "config.py", Path(__file__).resolve()}
    hits = [
        f"{path.relative_to(REPO)}:{number}: {line.strip()}"
        for path in files
        if path not in allowed
        for number, line in enumerate(path.read_text().splitlines(), 1)
        if old_name.search(line)
    ]

    assert unprefixed  # the pattern has something to find
    assert hits == []


def test_the_suite_s_settings_never_come_from_the_developer_s_env_file():
    # The repo's `.env` (BEARS_NAVIDROME_USERNAME, a BEARS_DISCOGS_TOKEN...) is for local runs
    # and live tests only (`-m live`): the app's `settings` in every other test ignore it.
    # Only the suite's own host is added (tests/conftest.py: its clients call `http://test`), and
    # the state folder is the test's own.
    expected = Settings(_env_file=None).model_dump() | {"allowed_hosts": "test"}
    assert settings.model_dump() | {"db_path": None} == expected | {"db_path": None}
    assert not settings.state_dir.is_relative_to("/app")


# Disabled modules (launch slice 02) ---------------------------------------------------------


def test_every_module_is_enabled_by_default():
    s = configured()

    assert all(s.module_enabled(name) for name in MODULES)


def test_disabled_modules_are_a_comma_separated_list_compared_ignoring_case_and_spaces():
    s = configured(disabled_modules=" Downloader, audio_editor ,")

    assert not s.module_enabled("downloader")
    assert not s.module_enabled("audio_editor")
    assert s.module_enabled("importer")
    assert check_environment(["BEARS_DISABLED_MODULES"], s).refusals == []


def test_all_five_modules_can_be_disabled():
    s = configured(disabled_modules="discovery,downloader,importer,library,audio_editor")

    assert not any(s.module_enabled(name) for name in MODULES)
    assert check_environment([], s).refusals == []


def test_an_unknown_module_name_refuses_start_listing_the_modules():
    check = check_environment([], configured(disabled_modules="library,audio-editor"))

    assert len(check.refusals) == 1
    assert "BEARS_DISABLED_MODULES" in check.refusals[0]
    assert "audio-editor" in check.refusals[0]
    assert "discovery, downloader, importer, library, audio_editor" in check.refusals[0]


def test_a_renamed_module_s_old_name_still_disables_it(monkeypatch):
    monkeypatch.setitem(MODULE_OLD_NAMES, "trimmer", "audio_editor")
    s = configured(disabled_modules="trimmer")

    assert not s.module_enabled("audio_editor")
    assert check_environment([], s).refusals == []


@pytest.mark.parametrize("old", [f"BEARS_MODULE_{name.upper()}_ENABLED" for name in MODULES])
def test_the_old_module_flags_refuse_start_naming_bears_disabled_modules(old):
    check = check_environment([old], configured())

    assert len(check.refusals) == 1
    assert "BEARS_DISABLED_MODULES" in check.refusals[0]


@pytest.mark.parametrize("folder", ["library_dir", "import_dir", "downloads_dir"])
@pytest.mark.parametrize("inside", [".", ".bears", ".bears/deeper"])
def test_a_state_folder_inside_a_music_folder_refuses_start_naming_both_settings(
    tmp_path, folder, inside
):
    # Set-aside files live in the state folder: inside the library Navidrome would index them,
    # inside the import folder the watcher would bring them back as Incoming tracks.
    music = tmp_path / "music"
    folders = {name: tmp_path / name for name in ("library_dir", "import_dir", "downloads_dir")}
    s = configured(**{**folders, folder: music, "db_path": music / inside / "bears.db"})

    check = check_environment([], s)

    assert len(check.refusals) == 1
    assert "BEARS_DB_PATH" in check.refusals[0]
    assert f"BEARS_{folder.upper()}" in check.refusals[0]


def test_a_state_folder_reached_through_a_symlink_is_compared_after_resolving(tmp_path):
    (tmp_path / "library").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "library")
    s = configured(library_dir=tmp_path / "library", db_path=tmp_path / "link/.bears/bears.db")

    check = check_environment([], s)

    assert len(check.refusals) == 1
    assert "BEARS_LIBRARY_DIR" in check.refusals[0]


def test_a_state_folder_beside_or_around_the_music_folders_passes(tmp_path):
    # scripts/dev's .dev-data/{library,import,downloads,state} layout; a music folder inside the
    # state folder (harmless for set-aside files); a name that only starts like the library's.
    dev = configured(
        library_dir=tmp_path / "library",
        import_dir=tmp_path / "import",
        downloads_dir=tmp_path / "downloads",
        db_path=tmp_path / "state/bears.db",
    )
    around = configured(library_dir=tmp_path / "state/library", db_path=tmp_path / "state/bears.db")
    prefix = configured(library_dir=tmp_path / "lib", db_path=tmp_path / "library/bears.db")

    for s in (dev, around, prefix):
        assert check_environment([], s).refusals == []
