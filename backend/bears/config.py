from pathlib import Path

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def also_unprefixed(name: str, default: str = ""):
    """A setting `.env.example` names without the BEARS_ prefix: read under BEARS_<name> or,
    failing that, <name>, from the environment or `.env`. Use it only for a name that is in
    `.env.example`."""
    return Field(default, validation_alias=AliasChoices(f"BEARS_{name}", name))


class Settings(BaseSettings):
    """App configuration. Every field is read from its BEARS_* name, in the environment or a
    `.env` in the working directory. The credentials `.env.example` names without the prefix
    (NAVIDROME_USERNAME, NAVIDROME_PASSWORD, APP_CONTACT, DISCOGS_TOKEN, SLSKD_API_KEY) are also
    read under that unprefixed name, so a local run picks up the same `.env` Compose uses. When
    both names are set in the same place, the BEARS_ one wins; as for every setting, the
    environment overrides `.env`. Compose's own names (PUID, PGID, DATA_DIR, LIBRARY_DIR,
    DOWNLOADS_DIR, NAVIDROME_URL, SLSKD_URL) are never read."""

    model_config = SettingsConfigDict(
        env_prefix="BEARS_", env_file=".env", extra="ignore", populate_by_name=True
    )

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

    navidrome_url: str = "http://navidrome:4533"
    navidrome_username: str = also_unprefixed("NAVIDROME_USERNAME")
    navidrome_password: str = also_unprefixed("NAVIDROME_PASSWORD")

    # The user's own slskd (Soulseek), and an API key configured on it. With no URL the
    # downloader has no Soulseek.
    slskd_url: str = ""
    slskd_api_key: str = also_unprefixed("SLSKD_API_KEY")

    # The user's own AcoustID user key (acoustid.org/api-key); without one AcoustID is off. Bears'
    # application key is in the code (`core/metadata_apis/acoustid.py`).
    acoustid_user_key: str = ""
    # Used in the MusicBrainz User-Agent header per their API etiquette.
    app_contact: str = also_unprefixed("APP_CONTACT")
    # A Discogs personal access token (Discogs → Settings → Developers); without one, cover
    # search leaves Discogs out.
    discogs_token: str = also_unprefixed("DISCOGS_TOKEN")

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

    module_discovery_enabled: bool = True
    module_downloader_enabled: bool = True
    module_importer_enabled: bool = True
    module_library_enabled: bool = True
    module_audio_editor_enabled: bool = True


settings = Settings()
