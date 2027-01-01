import difflib
import functools
import logging
import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import dotenv_values
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)


# The modules' names as BEARS_DISABLED_MODULES reads them. They're public: a renamed module keeps
# its old name working there through MODULE_OLD_NAMES (old -> new).
MODULES = ("discovery", "downloader", "importer", "library", "audio_editor")
MODULE_OLD_NAMES: dict[str, str] = {}


class Settings(BaseSettings):
    """App configuration. Every field is read only under its BEARS_* name (any case), in the
    environment or a `.env` in the working directory; the environment overrides `.env`. Adding a
    field adds a setting: `check_environment` knows it from here. The ones in `REQUIRED` default
    to empty and `check_environment` refuses start without them, so importing this module (tests,
    Alembic) never needs a configured install."""

    model_config = SettingsConfigDict(env_prefix="BEARS_", env_file=".env", extra="ignore")

    # The Docker mounts.
    import_dir: Path = Path("/data/import")
    library_dir: Path = Path("/data/library")
    # The downloader's own folder, also slskd's downloads folder; the importer doesn't watch it.
    downloads_dir: Path = Path("/data/downloads")

    # Deliberately outside the import/library mounts: this is Bears' own internal state,
    # not part of the music library the user curates.
    db_path: Path = Path("/app/state/bears.db")

    @property
    def state_dir(self) -> Path:
        """Bears' data folder: the database's folder, which also holds anything else Bears keeps
        for itself (e.g. the importer's Chosen covers)."""
        return self.db_path.parent

    # Required (see REQUIRED): the user's Navidrome and an account on it.
    navidrome_url: str = ""
    navidrome_username: str = ""
    navidrome_password: str = ""

    # The user's own slskd (Soulseek), and an API key configured on it. With no URL the
    # downloader has no Soulseek.
    slskd_url: str = ""
    slskd_api_key: str = ""

    # The user's own AcoustID user key (acoustid.org/api-key); without one AcoustID is off. Bears'
    # application key is in the code (`core/metadata_apis/acoustid.py`).
    acoustid_user_key: str = ""
    # The contact in the User-Agent MusicBrainz, Discogs and ListenBrainz get (their API
    # etiquette); empty: the project page, `bears.core.version.REPOSITORY_URL`.
    app_contact: str = ""
    # A Discogs personal access token (Discogs → Settings → Developers); without one, cover
    # search leaves Discogs out.
    discogs_token: str = ""

    # Navidrome's PID.Track / PID.Album expressions, mirrored here so core/pid.py can tell
    # whether an edit is about to change a track's/album's persistent ID. Defaults match
    # Navidrome's own current defaults; override if the user has customized their Navidrome config.
    pid_track_expr: str = "musicbrainz_trackid|albumid,discnumber,tracknumber,title"
    pid_album_expr: str = "musicbrainz_albumid|albumartistid,album,albumversion"
    # Navidrome's split rules for a single artist/album artist string (its `Tags.Artists.Split`),
    # mirrored the same way so the review page can show which artists Navidrome will make of a
    # Candidate without Separate artists. Matched ignoring case. Set as JSON, e.g.
    # BEARS_NAVIDROME_ARTIST_SPLIT='[" / ", "; "]', if you've customized Navidrome's.
    navidrome_artist_split: list[str] = [" / ", " feat. ", " feat ", " ft. ", " ft ", "; "]

    # Seconds between Library scans of the music folder (one also runs at startup); 0: none
    # after the startup scan, only on request.
    library_scan_interval: float = 3600
    # Seconds between checks of ListenBrainz for new Discovery Playlists (one also runs at
    # startup); 0: none after the startup check, only on Refresh.
    discovery_check_interval: float = 86400

    # The port Bears serves on inside its container (`python -m bears.serve`, the image's
    # HEALTHCHECK). Not 8000: a VPN container's control server can hold that in its network,
    # where Bears runs when it shares a VPN container with slskd (#37).
    port: int = Field(default=4545, ge=1, le=65535)

    # Names Bears answers to besides any IP address and `localhost`, comma-separated, e.g. the
    # name a reverse proxy serves it under: exact hostnames, matched ignoring case and port, no
    # wildcard (list each subdomain). Any other name in a request's Host gets 400, which is what
    # stops a page elsewhere from reaching Bears by DNS rebinding.
    allowed_hosts: str = ""

    # Modules turned off, comma-separated (any of MODULES, ignoring case and spaces). A disabled
    # module has no page, nav entry or routes, and its jobs and timers don't run; its data stays,
    # so enabling it again carries on where it was. Empty: every module is on.
    disabled_modules: str = ""

    def disabled(self) -> "DisabledModules":
        return _parse_disabled_modules(self.disabled_modules)

    def module_enabled(self, name: str) -> bool:
        return name not in self.disabled().off


@dataclass(frozen=True)
class DisabledModules:
    """What `BEARS_DISABLED_MODULES` says: the modules it turns off (an old name counts as its
    module's), and its entries that name no module."""

    off: frozenset[str]
    unknown: tuple[str, ...]


@functools.cache
def _parse_disabled_modules(text: str) -> DisabledModules:
    # Cached by the text: read on every request, and tests change the setting in place.
    off: set[str] = set()
    unknown: list[str] = []
    for entry in text.split(","):
        name = MODULE_OLD_NAMES.get(entry.strip().lower(), entry.strip().lower())
        if name in MODULES:
            off.add(name)
        elif name:
            unknown.append(entry.strip())
    return DisabledModules(frozenset(off), tuple(unknown))


# Settings Bears refuses to start without (left empty, they read as missing).
REQUIRED = ("navidrome_url", "navidrome_username", "navidrome_password")

# Append-only: a name Bears once read (or that its reference files once told users to set),
# mapped to what replaces it. Set anywhere Bears reads settings, it refuses start naming the
# replacement, so a renamed or removed setting is never silently ignored. When a setting is
# renamed or removed, add its old BEARS_ name here (uppercase) in the same change.
REMOVED_NAMES: dict[str, str] = {
    # Read unprefixed (as well as BEARS_*) until launch slice 01.
    "NAVIDROME_USERNAME": "BEARS_NAVIDROME_USERNAME",
    "NAVIDROME_PASSWORD": "BEARS_NAVIDROME_PASSWORD",
    "APP_CONTACT": "BEARS_APP_CONTACT",
    "DISCOGS_TOKEN": "BEARS_DISCOGS_TOKEN",
    "SLSKD_API_KEY": "BEARS_SLSKD_API_KEY",
    # Compose's own names in the old `.env.example`, passed on as BEARS_*.
    "NAVIDROME_URL": "BEARS_NAVIDROME_URL",
    "SLSKD_URL": "BEARS_SLSKD_URL",
    # Importer backlog 51: it was always the user's key, not an application key.
    "ACOUSTID_API_KEY": "BEARS_ACOUSTID_USER_KEY",
    "BEARS_ACOUSTID_API_KEY": "BEARS_ACOUSTID_USER_KEY",
    # Launch slice 02: one list of the modules turned off replaced a flag per module.
    "BEARS_MODULE_DISCOVERY_ENABLED": "BEARS_DISABLED_MODULES (list discovery to turn it off)",
    "BEARS_MODULE_DOWNLOADER_ENABLED": "BEARS_DISABLED_MODULES (list downloader to turn it off)",
    "BEARS_MODULE_IMPORTER_ENABLED": "BEARS_DISABLED_MODULES (list importer to turn it off)",
    "BEARS_MODULE_LIBRARY_ENABLED": "BEARS_DISABLED_MODULES (list library to turn it off)",
    "BEARS_MODULE_AUDIO_EDITOR_ENABLED": (
        "BEARS_DISABLED_MODULES (list audio_editor to turn it off)"
    ),
}

# Developer tooling's own variables (scripts/, the dev shell): never settings, never checked.
DEV_PREFIX = "BEARS_DEV_"


@dataclass
class EnvironmentCheck:
    refusals: list[str] = field(default_factory=list)  # each one stops Bears from starting
    warnings: list[str] = field(default_factory=list)  # logged; Bears starts


def setting_names() -> set[str]:
    """Every BEARS_* name Bears reads, uppercase."""
    return {f"BEARS_{name.upper()}" for name in Settings.model_fields}


def check_environment(names: Iterable[str], config: Settings) -> EnvironmentCheck:
    """The start check over the variable `names` set in the environment and `.env`
    (`environment_names()`), and the `config` read from them: a required setting left empty, a
    removed name or a state folder inside a music folder refuses start; an unknown BEARS_* name
    only warns, with the closest real setting when one is near (a typo). An invalid value never
    gets here: `Settings()` raises."""
    check = EnvironmentCheck()
    missing = [f"BEARS_{name.upper()}" for name in REQUIRED if not getattr(config, name)]
    if missing:
        check.refusals.append(f"Bears can't start: set {', '.join(missing)}.")
    unknown_modules = config.disabled().unknown
    if unknown_modules:
        check.refusals.append(
            f"Bears can't start: BEARS_DISABLED_MODULES names {', '.join(unknown_modules)}, "
            f"which isn't a module; the modules are {', '.join(MODULES)}."
        )
    check.refusals.extend(_state_folder_refusals(config))
    known = setting_names()
    for name in sorted({name.upper() for name in names}):
        if name in REMOVED_NAMES:
            check.refusals.append(
                f"Bears can't start: {name} is no longer read; set {REMOVED_NAMES[name]} instead."
            )
        elif name.startswith("BEARS_") and not name.startswith(DEV_PREFIX) and name not in known:
            near = difflib.get_close_matches(name, known, n=1, cutoff=0.8)
            hint = f"; did you mean {near[0]}?" if near else ""
            check.warnings.append(f"{name} isn't a Bears setting, so it's ignored{hint}")
    return check


@dataclass(frozen=True)
class MusicFolder:
    """One of the music folders Bears works in: its `Settings` field, what messages call it,
    what the user mounts there (in the image), and the modules that need it (none: needed
    whatever is on)."""

    field: str
    label: str
    mounted_from: str
    needed_by: tuple[str, ...] = ()

    def path(self, config: Settings) -> Path:
        return getattr(config, self.field)

    def needed(self, config: Settings) -> bool:
        return not self.needed_by or any(config.module_enabled(m) for m in self.needed_by)


# In the order the startup checks report them. The import folder: the Importer, and the
# Downloader, which hands finished files to it even while the Importer is off. The library
# folder always: the Library scan runs whatever modules are on. The downloads folder: only the
# Downloader.
MUSIC_FOLDERS = (
    MusicFolder(
        "import_dir", "the import folder", "your import folder", ("importer", "downloader")
    ),
    MusicFolder("library_dir", "the music library", "Navidrome's music folder"),
    MusicFolder(
        "downloads_dir", "the downloads folder", "slskd's downloads folder", ("downloader",)
    ),
)


def _state_folder_refusals(config: Settings) -> list[str]:
    """One refusal per music folder the state folder is in (#26), whatever modules are on:
    files Bears sets aside live there, so inside the library Navidrome would index them as
    second copies (and the Library's scan find them), inside the import folder they'd come back
    as Incoming tracks, and inside the downloads folder they'd be mixed with slskd's downloads.
    A music folder inside the state folder is harmless."""
    state = config.state_dir.resolve()
    refusals = []
    for music in MUSIC_FOLDERS:
        if state.is_relative_to(music.path(config).resolve()):
            refusals.append(
                f"Bears can't start: BEARS_DB_PATH ({config.db_path}) puts Bears' own data "
                f"folder inside {music.label}, BEARS_{music.field.upper()} "
                f"({music.path(config)}), and the "
                f"files Bears sets aside would land among your music there. Set BEARS_DB_PATH to "
                f"a file in a folder of its own outside it, such as /app/state/bears.db."
            )
    return refusals


def environment_names() -> list[str]:
    """Every variable name in the environment and in the `.env` Settings reads."""
    env_file = Path(Settings.model_config["env_file"])
    from_file = dotenv_values(env_file) if env_file.is_file() else {}
    return [*os.environ, *from_file]


class SettingsRefused(Exception):
    """Bears won't start with this configuration; the message says why and what to set."""


def enforce_environment(config: Settings, *, log_problems: bool = True) -> None:
    """Run `check_environment` over this process's environment and `.env`: log each warning and
    refusal (unless `log_problems` is off, for a caller that runs before the app does it, and
    prints the refusals itself), then raise `SettingsRefused` with every refusal."""
    check = check_environment(environment_names(), config)
    if log_problems:
        for warning in check.warnings:
            log.warning(warning)
        for refusal in check.refusals:
            log.error(refusal)  # on its own line, above the traceback uvicorn prints
    if check.refusals:
        raise SettingsRefused("\n".join(check.refusals))


settings = Settings()
