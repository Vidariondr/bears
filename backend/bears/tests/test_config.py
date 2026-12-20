"""Settings seam: which names `.env` and the environment are read under.

Every test builds `Settings` against a temporary `.env` and a cleaned environment, never the
developer's real `.env`."""

import pytest

from bears.config import Settings, settings

# Field -> its unprefixed `.env.example` name.
UNPREFIXED = {
    "acoustid_api_key": "ACOUSTID_API_KEY",
    "app_contact": "APP_CONTACT",
    "navidrome_username": "NAVIDROME_USERNAME",
    "navidrome_password": "NAVIDROME_PASSWORD",
    "discogs_token": "DISCOGS_TOKEN",
}


@pytest.fixture
def clean_env(monkeypatch):
    for name in [*UNPREFIXED.values(), "NAVIDROME_URL", "LIBRARY_DIR"]:
        monkeypatch.delenv(name, raising=False)
        monkeypatch.delenv(f"BEARS_{name}", raising=False)
    return monkeypatch


def settings_from(tmp_path, dotenv: str) -> Settings:
    path = tmp_path / ".env"
    path.write_text(dotenv)
    return Settings(_env_file=path)


def test_dotenv_unprefixed_credentials_are_read(tmp_path, clean_env):
    s = settings_from(
        tmp_path,
        "ACOUSTID_API_KEY=key123\nAPP_CONTACT=me@example.org\n"
        "NAVIDROME_USERNAME=bob\nNAVIDROME_PASSWORD=hunter2\n",
    )

    assert s.acoustid_api_key == "key123"
    assert s.app_contact == "me@example.org"
    assert s.navidrome_username == "bob"
    assert s.navidrome_password == "hunter2"


@pytest.mark.parametrize("field,name", UNPREFIXED.items())
def test_prefixed_name_wins_in_dotenv(tmp_path, clean_env, field, name):
    s = settings_from(tmp_path, f"{name}=plain\nBEARS_{name}=prefixed\n")

    assert getattr(s, field) == "prefixed"


@pytest.mark.parametrize("field,name", UNPREFIXED.items())
def test_prefixed_name_wins_in_environment(tmp_path, clean_env, field, name):
    clean_env.setenv(name, "plain")
    clean_env.setenv(f"BEARS_{name}", "prefixed")

    assert getattr(settings_from(tmp_path, ""), field) == "prefixed"


@pytest.mark.parametrize("field,name", UNPREFIXED.items())
def test_environment_beats_dotenv_as_for_every_setting(tmp_path, clean_env, field, name):
    """The prefix decides only between two names in the same place: the environment still
    overrides `.env`, as it does for every setting."""
    clean_env.setenv(name, "plain-env")

    s = settings_from(tmp_path, f"BEARS_{name}=prefixed-dotenv\n")

    assert getattr(s, field) == "plain-env"


def test_unprefixed_environment_is_read(tmp_path, clean_env):
    clean_env.setenv("ACOUSTID_API_KEY", "from-env")

    assert settings_from(tmp_path, "").acoustid_api_key == "from-env"


def test_other_settings_ignore_unprefixed_names(tmp_path, clean_env):
    clean_env.setenv("LIBRARY_DIR", "/elsewhere")

    s = settings_from(tmp_path, "NAVIDROME_URL=http://elsewhere:4533\n")

    assert s.navidrome_url == "http://navidrome:4533"
    assert str(s.library_dir) == "/data/library"


def test_prefixed_name_still_reads_every_other_setting(tmp_path, clean_env):
    s = settings_from(tmp_path, "BEARS_NAVIDROME_URL=http://localhost:4533\n")

    assert s.navidrome_url == "http://localhost:4533"


def test_the_suite_s_settings_never_come_from_the_developer_s_env_file():
    # The repo's `.env` (NAVIDROME_USERNAME=admin, a DISCOGS_TOKEN...) is for local runs and
    # live tests only (`-m live`): the app's `settings` in every other test ignore it.
    assert settings.model_dump() == Settings(_env_file=None).model_dump()
